# Cache experiment: the free-room search

PostgreSQL is the source of truth. Redis keeps copies of search answers for 30 seconds.

## Measurements

1,000 searches for 12–14 Nov, one after another, with `python tools/measure.py`, on my laptop (Windows 11,
the app and Docker on the same machine). The database still had the P07 rows (R101 Cancelled, R102 Confirmed
for R7 12–14 Nov), so every search answered R8 only.

| Run | Searches | Database queries | Cache hits | Average | p95 |
|---|---|---|---|---|---|
| No cache | 1,000 | 2,000 | 0 | 5.6 ms | 10.5 ms |
| Cache-aside, TTL 30 s | 1,000 | 2 | 999 | 2.0 ms | 4.2 ms |

No cache, as printed:

```text
1000 searches for 2026-11-12 to 2026-11-14
Average: 5.6 ms
p95: 10.5 ms
Total: 5.6 s
GET /stats difference: {"searches":1000,"databaseQueries":2000,"cacheHits":0,"cacheMisses":0}
```

Cache-aside, TTL 30 s, after `docker compose exec cache redis-cli FLUSHALL` (answered `OK`), as printed:

```text
1000 searches for 2026-11-12 to 2026-11-14
Average: 2.0 ms
p95: 4.2 ms
Total: 2.0 s
GET /stats difference: {"searches":1000,"databaseQueries":2,"cacheHits":999,"cacheMisses":1}
```

- Both runs meet S1 (p95 ≤ 1 s) by far on this laptop: 10.5 ms without the cache, 4.2 ms with it. This was one
  client, one search at a time, two rooms; it is not the 200-guests-a-minute load test (P23).
- The cache removed 1,998 of 2,000 database queries (only the first search missed and asked about R7 and R8).
  With 40 rooms that would be 39,960 of 40,000.

## Stale result (Step 5, before invalidation)

After `docker compose down -v` and `up -d` (empty database, empty cache), all four requests sent within the same
second (13:46:31):

```text
GET /rooms/availability?checkIn=2026-11-12&checkOut=2026-11-14
{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R7","type":"Standard"},{"number":"R8","type":"Deluxe"}],"next":null}
200
POST /reservations  (docs/requests/maya-r7.json)
{"id":"R101","status":"Confirmed","notificationFailed":false}
201
GET /rooms/availability?checkIn=2026-11-12&checkOut=2026-11-14
{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R7","type":"Standard"},{"number":"R8","type":"Deluxe"}],"next":null}
200
POST /reservations  (docs/requests/omar-r7.json)
{"title":"Unavailable","status":409,"detail":"The room is booked for at least one night of this stay."}
409
```

1. Empty cache. Search 12–14 Nov: R7 and R8 (a miss: the answer is cached for 30 s).
2. Maya books R7 for 12–14 Nov: 201 R101. PostgreSQL has it; the cached copy was not touched.
3. Search again within 30 s: R7 and R8. STALE: R7 is booked.
4. Omar asks for R7 for 13–15 Nov: 409 Unavailable. Booking reads PostgreSQL, not the cache, so the booking rule
   still holds.

## After invalidation (Step 6)

POST (only for 201) and DELETE (only for 204) now run `INCR availability:version` after the unit of work. The
same four requests, again from an empty database and cache:

```text
GET  search 12–14 Nov  -> 200 {"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R7","type":"Standard"},{"number":"R8","type":"Deluxe"}],"next":null}
POST Maya R7 12–14 Nov -> 201 {"id":"R101","status":"Confirmed","notificationFailed":false}
GET  search 12–14 Nov  -> 200 {"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R8","type":"Deluxe"}],"next":null}
POST Omar R7 13–15 Nov -> 409 {"title":"Unavailable","status":409,"detail":"The room is booked for at least one night of this stay."}
```

The third answer is fresh: R8 only. `redis-cli KEYS "availability:*"` afterwards showed `availability:version`,
`availability:v0:2026-11-12:2026-11-14` (the old copy, no longer reachable) and
`availability:v1:2026-11-12:2026-11-14` (the new one).

Test: removing the invalidate line from POST made `test_a_booking_and_a_cancel_make_the_next_search_fresh` fail
(the second search still listed R7: `AssertionError: '...[{"number":"R8"...' != '...[{"number":"R7"...'`);
with the line back, `Ran 14 tests` / `OK`.

## Hot key and the next bottleneck (Step 7)

`python tools/measure.py 2026-12-31 2027-01-02`:

```text
1000 searches for 2026-12-31 to 2027-01-02
Average: 1.9 ms
p95: 3.9 ms
Total: 1.9 s
GET /stats difference: {"searches":1000,"databaseQueries":2,"cacheHits":999,"cacheMisses":1}
```

Keys right after it: `availability:v1:2026-12-31:2027-01-02`, `availability:v1:2026-11-12:2026-11-14`,
`availability:v0:2026-11-12:2026-11-14` and `availability:version`. Then Maya booked R7 for 31 Dec–2 Jan
(docs/requests/maya-r7-newyear.json, 201 R102) and I searched those dates once (200, R8 only): a new key
`availability:v2:2026-12-31:2027-01-02` (TTL 29 s) appeared next to the old v1 one. 32 seconds later only
`availability:version` was left: Redis had dropped every copy after its 30 s.

- New Year: everyone searches 31 Dec–2 Jan, so one key answers almost every search; it is a hot key, and even
  with several Redis servers it lives on one of them.
- Every New Year booking raises the version, so in a busy sale each booking throws that copy away and the next
  search asks PostgreSQL again; the cache helps least exactly when bookings are frequent.
- Searches now cost Redis, not PostgreSQL. What is left for PostgreSQL is POST /reservations: 3 questions per
  booking (has_overlap, next_id, save), and they must be exact. That is the next bottleneck, and two bookings at
  the same moment can still both pass the check: P09.

## When Redis is down

I stopped Redis (`docker compose stop cache`) with the app running. A search and a booking (Nora, R8, 20–22 Nov)
both got no answer within curl's 20 s limit (`000 in 20.01s`), and the app log shows
`redis.exceptions.ConnectionError: Error 10061 connecting to localhost:16379`. The booking was still saved:
psql listed `R103 | Nora | R8 | 2026-11-20 | 2026-11-22 | Confirmed`, because the version is raised only after
the unit of work. `docker compose start cache` and a restart of the app made everything work again.

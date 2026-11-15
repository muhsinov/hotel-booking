# ADR-002: Cache the free-room search in Redis

Status: Accepted, 15 November 2026

## Context

The search asks PostgreSQL once per room. My measurement (docs/cache-experiment.md) counted 2,000 database
queries for 1,000 searches with two rooms; with the 40 rooms of docs/capacity.md that is 40,000, and 133 queries a
second at the peak. The answer to a search changes only when someone books or cancels. The booking rule (no two
Confirmed reservations of a room share a night) must never depend on a copy that may be old.

## Decision

- Cache-aside for the free-room search only: Redis first, PostgreSQL on a miss, then keep a copy.
- Key `availability:v{version}:{checkIn}:{checkOut}`, value the free room numbers ("R7,R8"), TTL 30 seconds.
- Every successful booking (201) and cancel (204) runs `INCR availability:version` after the unit of work, so
  every older copy becomes unreachable at once.
- POST /reservations and DELETE /reservations/{id} never read the cache: BookingService asks PostgreSQL, the
  source of truth. Redis has no volume: it holds only copies.

## Alternatives considered

- No cache: simplest and always fresh, but 2 queries per room per search (2,000 per 1,000 searches here).
- TTL only: fast, but after a booking the search lies for up to 30 s (seen in Step 5: R7 listed after Maya
  booked it).
- Invalidation only, no TTL: fresh after every change the app knows about, but a copy that is ever missed (a
  change written by another program, a lost INCR) would stay wrong forever.

## Consequences

+ 2 database queries instead of 2,000 for 1,000 searches (999 hits, 1 miss); on my laptop p95 went from
  10.5 ms to 4.2 ms and the average from 5.6 ms to 2.0 ms.
+ A stale copy can mislead a search, never a booking: Omar still got 409 while the stale list showed R7.
- A busy sale (New Year) raises the version with every booking, so the hot key is thrown away often and the
  search falls back to PostgreSQL exactly when it is busiest.
- Redis is one more program to run. The app starts only when Redis answers, and while it is down the search and
  the booking answer nothing (seen: no answer within 20 s, `redis.exceptions.ConnectionError`), although the
  booking itself is already saved in PostgreSQL. A fallback to PostgreSQL is not built yet.

## Revisit when

Bookings limit the app (P09 is the next step), the hit rate under real load (P23) is much lower than in this
one-client experiment, or Redis outages are seen in practice (then add the fallback).

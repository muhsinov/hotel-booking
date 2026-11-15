# The interleaving that double-books R7

## What I ran

The app with `HOTEL_SLOW_STEP=1` on http://localhost:5080 (PostgreSQL on 15432, Redis on 16379), then
`python tools/race_http.py`: two `POST /reservations` for R7, 2026-11-12 to 2026-11-14, Maya first and
Omar 0.5 s later. The first run, on 15 November 2026:

```text
Two bookings for R7, 2026-11-12 to 2026-11-14, sent at the same moment.

Maya -> 201 Created   {"id":"R104","status":"Confirmed","notificationFailed":false}
Omar -> 201 Created   {"id":"R105","status":"Confirmed","notificationFailed":false}

Confirmed reservations for R7 on 12-14 Nov: 2
DOUBLE BOOKED: the room has two confirmed reservations for the same nights.
```

The ids start at R104 because my database already held R101-R103 from P07 and P08; the sequence was
started above them with `setval` (it said 104). Before the run I cancelled R101 (Maya's old 12-14 Nov
booking, `DELETE /reservations/R101` -> 204) so that R7 was free for those nights.

In psql afterwards:

```text
  id  | room |  check_in  | check_out  |  status
------+------+------------+------------+-----------
 R102 | R7   | 2026-12-31 | 2027-01-02 | Confirmed
 R104 | R7   | 2026-11-12 | 2026-11-14 | Confirmed
 R105 | R7   | 2026-11-12 | 2026-11-14 | Confirmed
(3 rows)
```

R102 is Maya's New Year stay; R104 and R105 are the same room for the same nights.

## The interleaving, statement by statement

To see the real order I switched on PostgreSQL's statement log (`ALTER SYSTEM SET log_statement = 'all'`,
switched off again afterwards), cancelled R104 and R105, and ran the race tool once more. It double-booked
again, as R106 (Maya) and R107 (Omar). The times and the process ids ([46] = Maya's connection, [47] =
Omar's) are from that log:

| # | Time (UTC) | Maya's request [46] | Omar's request [47] | What the database holds |
|---|---|---|---|---|
| 1 | 08:55:15.341 | `BEGIN`; `SELECT EXISTS (… R7 overlapping 12-14 Nov …)` -> false | | no confirmed reservation for R7 on 12-14 Nov |
| 2 | 08:55:15.824 | (sleeping: HOTEL_SLOW_STEP) | `BEGIN`; `SELECT EXISTS (…)` -> false | unchanged: Maya has inserted nothing yet |
| 3 | 08:55:16.344 | `SELECT nextval('reservation_ids')` -> 106 | (sleeping) | unchanged |
| 4 | 08:55:16.347 | `INSERT R106` | | R106 exists, uncommitted, invisible to Omar |
| 5 | 08:55:16.350 | `COMMIT` | | R106 Confirmed, visible to everyone |
| 6 | 08:55:16.828 | | `SELECT nextval('reservation_ids')` -> 107 | unchanged |
| 7 | 08:55:16.830 | | `INSERT R107` | R106 committed, R107 uncommitted |
| 8 | 08:55:16.831 | | `COMMIT` | R106 and R107 both Confirmed for R7, 12-14 Nov |

On my run Maya even committed (row 5) before Omar inserted (row 7). It does not matter: Omar's decision
was made in row 2, when the answer was still "no overlap", and nothing asks the question again before
his INSERT. The gap is everything between a request's check and its own INSERT.

## Which anomaly this is

Write skew. Neither request overwrote the other's row: both read the same set (Confirmed reservations
of R7 that share a night with 12-14 Nov), found it empty, and each inserted a different new row.

Repeatable Read does not stop it: it promises that a row you have read does not change under you, and
no row either request read ever changed. The set was empty, and adding a row to it is not "changing a
row you read". (Serializable would spot the pattern and abort one of the two.)

## Why `SELECT ... FOR UPDATE` on the reservations does not help

At check time the query returns no rows, so `FOR UPDATE` locks nothing and Omar does not wait. You
cannot lock the row that should stop you, because it does not exist yet.

## The four repairs, and what each one cost

| Repair | Did it stop the double booking? | What it cost, measured on my laptop |
|---|---|---|
| In-process lock | | |
| `SELECT ... FOR UPDATE` on a guard row | | |
| Optimistic version checking | | |
| Exclusion constraint | | |

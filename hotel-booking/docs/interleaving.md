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
| In-process lock | With one instance, yes. With two, no. | Nothing measurable: `python main.py --race` (list store) printed `Maya: Accepted R101`, `Omar: Unavailable`, "Only one guest has R7." But with two copies of the app (5080 and 5081, one PostgreSQL) the race gave R108 and R109, both 201. The lock lives in one process, and the PostgreSQL store is not even behind it. |
| `SELECT ... FOR UPDATE` on a guard row | Yes | Omar waited **2.296 s** at his `FOR UPDATE` (psql `	iming`) and returned the moment Maya committed (both clocks 08:59:12.809); then he saw count 1 and inserted nothing. Every booking of a room queues behind the one in front, for as long as its transaction lasts. |
| Optimistic version checking | Yes | **Nobody waited**: every statement took under 17 ms. Both read `version = 0`; Omar's `UPDATE ... WHERE version = 0` said `UPDATE 1`, Maya's said `UPDATE 0` (0.587 ms, no lock, no error). Maya rolled back and did all her work again: version 1, count 1, refused. The loser pays by redoing, not by waiting. |
| Exclusion constraint | Yes | One table only; a refusal (SQLSTATE 23P01) the store has to map to `OverlapRejected`; and it would not switch on until I cancelled the double booking already in the table (R115). Every writer is covered, psql included. The index's cost per INSERT was not measured. |

A rule that several processes must obey has to live in the one thing they all share: the database.

## Step 5: `SELECT ... FOR UPDATE` on a guard row, measured

The guard table, created in psql (Reservations owns it; it never writes the rooms table):

```sql
CREATE TABLE room_booking_guard (
    room    text PRIMARY KEY,
    version integer NOT NULL DEFAULT 0
);
INSERT INTO room_booking_guard (room) VALUES ('R7'), ('R8');
```

Two psql sessions (`docker compose exec db psql -U hotel -d hotel`) ran at the same time. Terminal A held its
transaction open after the overlap check; terminal B was started about 5 s later. The `at` lines are the
server's `clock_timestamp()`, the waits are psql's `\timing`. R7 was free for 12-14 Nov at the start.

Terminal A (Maya):

```text
BEGIN;
SELECT version FROM room_booking_guard WHERE room = 'R7' FOR UPDATE;
 version
---------
       0
Time: 48.639 ms
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 08:59:06.924
SELECT count(*) FROM reservations WHERE room = 'R7' AND status = 'Confirmed' AND check_in < '2026-11-14' AND '2026-11-12' < check_out;
 count
-------
     0
INSERT INTO reservations (...) VALUES ('R' || nextval('reservation_ids'), 'Maya', ..., 'R7', '2026-11-12', '2026-11-14', 'Confirmed') RETURNING id;
  id
------
 R112
INSERT 0 1
COMMIT;
COMMIT
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 08:59:12.809
```

Terminal B (Omar):

```text
BEGIN;
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 08:59:10.512
SELECT version FROM room_booking_guard WHERE room = 'R7' FOR UPDATE;
 version
---------
       0
Time: 2296.037 ms (00:02.296)
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 08:59:12.809
SELECT count(*) FROM reservations WHERE room = 'R7' AND status = 'Confirmed' AND check_in < '2026-11-14' AND '2026-11-12' < check_out;
 count
-------
     1
COMMIT;
```

In time order:

| Time (UTC) | Maya (A) | Omar (B) |
|---|---|---|
| 08:59:06.924 | holds the lock on the R7 guard row; overlap check sees 0 | |
| 08:59:10.512 | (transaction open) | `BEGIN`; `SELECT ... FOR UPDATE` ... waiting ... |
| 08:59:12.809 | `INSERT R112`, `COMMIT`: the lock is released | the wait ends after 2.296 s |
| 08:59:12.809 | | overlap check sees 1; nothing inserted, `COMMIT` |

A first run, with less time between the two terminals, gave the same picture: Omar waited 1.355 s and saw
count 1. Omar waited for a room he was never going to get. Inside the app the wait would include anything
else in the transaction, such as the confirmation email.

## Step 6: optimistic version checking, measured

I reset the guard rows (`UPDATE room_booking_guard SET version = 0;` -> `UPDATE 2`) and cancelled Maya's
R112 from Step 5 (`DELETE /reservations/R112` -> 204), so R7 was free again. Terminal A read, checked, then
paused about 9 s before its UPDATE; terminal B started about 5 s after A and ran straight through.

Terminal A (Maya):

```text
BEGIN;
SELECT version FROM room_booking_guard WHERE room = 'R7';
 version
---------
       0
Time: 16.858 ms
SELECT count(*) FROM reservations WHERE room = 'R7' AND status = 'Confirmed' AND check_in < '2026-11-14' AND '2026-11-12' < check_out;
 count
-------
     0
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 08:59:56.619
UPDATE room_booking_guard SET version = version + 1 WHERE room = 'R7' AND version = 0;
UPDATE 0
Time: 0.587 ms
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 09:00:05.639
ROLLBACK;
BEGIN;
SELECT version FROM room_booking_guard WHERE room = 'R7';
 version
---------
       1
SELECT count(*) FROM reservations WHERE room = 'R7' AND status = 'Confirmed' AND check_in < '2026-11-14' AND '2026-11-12' < check_out;
 count
-------
     1
ROLLBACK;
```

Terminal B (Omar):

```text
BEGIN;
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 09:00:01.021
SELECT version FROM room_booking_guard WHERE room = 'R7';
 version
---------
       0
SELECT count(*) FROM reservations WHERE room = 'R7' AND status = 'Confirmed' AND check_in < '2026-11-14' AND '2026-11-12' < check_out;
 count
-------
     0
UPDATE room_booking_guard SET version = version + 1 WHERE room = 'R7' AND version = 0;
UPDATE 1
Time: 1.457 ms
INSERT INTO reservations (...) VALUES ('R' || nextval('reservation_ids'), 'Omar', ..., 'R7', '2026-11-12', '2026-11-14', 'Confirmed') RETURNING id;
  id
------
 R113
INSERT 0 1
COMMIT;
SELECT to_char(clock_timestamp(), 'HH24:MI:SS.MS') AS at;
 09:00:01.033
```

In time order:

| Time (UTC) | Maya (A) | Omar (B) |
|---|---|---|
| 08:59:56.619 | read version 0 (no lock); overlap check sees 0 | |
| 09:00:01.021 | (still working) | read version 0 too; overlap check sees 0 |
| 09:00:01.033 | | `UPDATE ... WHERE version = 0` -> `UPDATE 1`; `INSERT R113`; `COMMIT` |
| 09:00:05.639 | `UPDATE ... WHERE version = 0` -> `UPDATE 0`: somebody booked first | |
| 09:00:05.639 | `ROLLBACK`; again: version 1, overlap check 1, refused | |

The retry has to redo everything, including the overlap check: the first answer was proven stale, so
retrying only the UPDATE would save a booking the check never approved. A real retry loop also needs a
limit. Both repairs protect only the code that remembers to use the guard row; a plain INSERT (like the ones
in these psql sessions, if they skipped the guard) goes straight past them.

## Step 7: what it took to turn the constraint on

All in psql against the running database. R7 had to hold a double booking for this, as it would after
Step 1, but I had cancelled mine to re-run the races. So I cancelled R113 (Step 6) and ran the race tool
across both instances once more: R114 (Maya) and R115 (Omar), both 201.

The first ALTER TABLE, before btree_gist (psql printed the error after echoing the next line; stderr and
stdout reach the terminal separately):

```text
ERROR:  data type text has no default operator class for access method "gist"
HINT:  You must specify an operator class for the index or define a default operator class for the data type.
```

After `CREATE EXTENSION IF NOT EXISTS btree_gist;` the same ALTER TABLE met the double booking:

```text
ERROR:  could not create exclusion constraint "reservations_no_overlap"
DETAIL:  Key (room, daterange(check_in, check_out, '[)'::text))=(R7, [2026-11-12,2026-11-14)) conflicts with key (room, daterange(check_in, check_out, '[)'::text))=(R7, [2026-11-12,2026-11-14)).
```

One of the two guests had to lose the room (a real hotel would phone Omar):

```text
UPDATE reservations SET status = 'Cancelled' WHERE id = 'R115';
UPDATE 1
ALTER TABLE reservations
    ADD CONSTRAINT reservations_no_overlap
    EXCLUDE USING gist (
        room WITH =,
        daterange(check_in, check_out, '[)') WITH &&
    ) WHERE (status = 'Confirmed');
ALTER TABLE
DROP TABLE room_booking_guard;
DROP TABLE
```

A direct INSERT, with the app not involved (R114 was Confirmed for 12-14 Nov):

```text
INSERT INTO reservations (id, guest_name, guest_email, room, check_in, check_out, status)
VALUES ('R999', 'Direct Insert', 'direct@example.com', 'R7', '2026-11-13', '2026-11-15', 'Confirmed');
ERROR:  conflicting key value violates exclusion constraint "reservations_no_overlap"
DETAIL:  Key (room, daterange(check_in, check_out, '[)'::text))=(R7, [2026-11-13,2026-11-15)) conflicts with existing key (room, daterange(check_in, check_out, '[)'::text))=(R7, [2026-11-12,2026-11-14)).
```

Then the store mapped the refusal (23P01 on `reservations_no_overlap` -> `OverlapRejected` -> Unavailable),
both instances were restarted with `HOTEL_SLOW_STEP=1`, R114 was cancelled, and the race tool ran again
across two instances:

```text
Two bookings for R7, 2026-11-12 to 2026-11-14, sent at the same moment.
Maya -> http://localhost:5080   Omar -> http://localhost:5081

Maya -> 201 Created   {"id":"R116","status":"Confirmed","notificationFailed":false}
Omar -> 409 Conflict   {"title":"Unavailable","status":409,"detail":"The room is booked for at least one night of this stay."}

Confirmed reservations for R7 on 12-14 Nov: 1
CORRECT: one booking was accepted and one was refused.
```

```text
  id  | room |  check_in  | check_out  |  status
------+------+------------+------------+-----------
 R102 | R7   | 2026-12-31 | 2027-01-02 | Confirmed
 R116 | R7   | 2026-11-12 | 2026-11-14 | Confirmed
(2 rows)
```

Omar's request passed the pre-check (it ran before Maya's INSERT) and was refused by the constraint itself;
the PostgreSQL log shows it at 09:02:37.351 UTC: `ERROR: conflicting key value violates exclusion constraint
"reservations_no_overlap"` on the app's `INSERT INTO reservations ... VALUES ($1::VARCHAR, ...)`.

With one instance (R116 cancelled first) the result was the same: Maya 201 as R118, Omar 409, one
Confirmed row. R117 is missing because Omar's refused INSERT had already taken it from the sequence, which
does not roll back; gaps in the ids are expected.

## What I kept

The exclusion constraint, with the pre-check left in front of it for the ordinary case. See
docs/adr-003-booking-concurrency.md.

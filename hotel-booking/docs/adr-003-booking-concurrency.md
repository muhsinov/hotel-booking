# ADR-003: The database keeps the booking rule (exclusion constraint)

Status: Accepted, 15 November 2026

## Context

The rule: a room never has two Confirmed reservations that share a night (half-open stays). `reserve()`
checks for an overlap and then inserts, in two separate statements. Two bookings that both check before
either inserts are both accepted: my race tool double-booked R7 for 12-14 Nov on every run (R104 + R105,
R106 + R107, and across two instances R108 + R109, R114 + R115). The anomaly is write skew: both read the
same empty set and each inserted a new row, so Repeatable Read does not stop it, and `SELECT ... FOR
UPDATE` on the reservations locks nothing because there is no row yet. The full trace, taken from
PostgreSQL's statement log, is in docs/interleaving.md.

## Decision

- PostgreSQL enforces the rule with a named exclusion constraint (in db/init.sql and in the running database):

  ```sql
  CREATE EXTENSION IF NOT EXISTS btree_gist;
  ALTER TABLE reservations
      ADD CONSTRAINT reservations_no_overlap
      EXCLUDE USING gist (
          room WITH =,
          daterange(check_in, check_out, '[)') WITH &&
      ) WHERE (status = 'Confirmed');
  ```

- Every store promises that `save` raises `OverlapRejected` instead of writing an overlap. The PostgreSQL
  store keeps it by mapping SQLSTATE 23P01 on `reservations_no_overlap` (and nothing else) to
  `OverlapRejected`, inside a savepoint; the list store keeps it with a check under its lock.
- `BookingService.reserve` keeps the pre-check in front for the ordinary case and answers `Unavailable` (409)
  for `OverlapRejected` too, so a guest never sees a database error.
- Reservation ids come from the sequence `reservation_ids`, not from counting rows.

## Alternatives considered

- **In-process lock** (the list store's `threading.Lock`): stops the race inside one process (`--race`:
  "Only one guest has R7."), but with two instances on 5080 and 5081 the race still gave two 201s. A lock
  lives in one process, and the PostgreSQL store was never behind it. Rejected: we must be able to run more
  than one copy.
- **`SELECT ... FOR UPDATE` on a guard row** (`room_booking_guard`, one row per room): works, measured in
  two psql sessions: Omar waited **2.296 s** at his `FOR UPDATE` (1.355 s on a first run) for a room he was
  then refused. Every booking of a room queues behind the one in front for the whole transaction, including
  the confirmation email inside it. It also protects only code that remembers to take the lock. Rejected.
- **Optimistic version checking** on the same guard row: works, measured: nobody waited (every statement
  under 17 ms); Omar's `UPDATE ... WHERE version = 0` gave `UPDATE 1`, Maya's `UPDATE 0`, and Maya had to
  roll back and redo the whole booking (version 1, overlap 1, refused). Needs a retry loop with a limit in
  the app, and it too protects only code that uses it. Rejected in favour of a rule nothing can skip.
- **Serializable isolation**: would abort one of the two transactions, but every request would need retry
  handling for serialization failures. Not tried today.

## Consequences

+ The rule holds however many instances run and whoever writes: a direct INSERT typed into psql was
  refused (`conflicting key value violates exclusion constraint "reservations_no_overlap"`), and the race
  across two instances now gives one 201 (R116) and one 409, with one Confirmed row.
+ Nobody waits for a lock; the loser gets the same readable 409 as the pre-check gives.
- The constraint would not switch on over the existing data: the first ALTER TABLE failed on the double
  booking R114/R115, and I had to cancel R115 first (a real hotel would have to phone the guest). Before
  that, it failed without btree_gist (`data type text has no default operator class for access method "gist"`).
- The store has to recognise one specific error (23P01 + the constraint's name). A different
  IntegrityError, such as a duplicate id (23505), is re-raised as a real fault, never turned into a 409.
- It covers only a rule that fits inside one table. A rule that needs another table (rooms out of service,
  P17's deposits) cannot be written this way.
- A refused INSERT still used a number from the sequence, so ids have gaps (R117 is missing).
- Every Confirmed INSERT also updates a GiST index. I did not measure that cost.

## When to revisit

- The booking rule needs data from another table (for example "out of service" rooms in the Rooms module):
  then a guard row or Serializable is needed again.
- Write load grows enough for the GiST index or refused INSERTs to show up in a measurement (P23).
- The reservations move out of this PostgreSQL database (a separate Reservations service or another store).

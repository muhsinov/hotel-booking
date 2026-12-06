# P03 design notes

## Why design before code

Low-level design decides which classes exist (Guest, Room, DateRange, Reservation, ReservationStore,
BookingService, EmailSender), what each one keeps and does, and who calls whom — so a rule such as
"two stays share a night" is written in exactly one place (DateRange.overlaps) and every screen calls it.

## Where the methods live

- `cancel()` lives in **Reservation**: cancelling only changes the reservation's own status, and only the
  reservation knows that status. Nothing is deleted, so the history stays.
- `has_overlap(room, stay)` lives in **ReservationStore**: answering it needs all reservations, and only the
  store can see all of them; it asks each reservation `blocks(room, stay)`.

## Activity traces

- Omar, R7, 13–15 November (Maya has 12–14): first diamond, is check-out after check-in? Yes. Second diamond,
  does a Confirmed booking share a night? Yes, the 13th. Ends at "Unavailable · save nothing".
- Nora, R7, 14–16 November (Maya has 12–14): first diamond: Yes (16 > 14). Second diamond: No (Maya leaves on
  the 14th, no shared night). Save the reservation → send confirmation → ends at "Accepted R102".
- Omar, R8, 15–15 November: first diamond: No (check-out is not after check-in). Ends at
  "InvalidDates · save nothing"; the second diamond is never reached.

## Prediction

Prediction from the rule: Nora's request (R7, 14–16) shares no night with Maya's 12–14, so I expect
"Nora books R7 14-16 Nov: Accepted R102" — R102 because R101 is Maya's and Omar's request saved nothing.
Result of the run: exactly that line was printed.

## The race

Prediction: if Maya and Omar book R7 for 12–14 November at the same moment, I expect R7 to end up with
**2** Confirmed reservations, because nothing stops the second request between its check and its save.

Output on my laptop (`python hotel_booking.py --race`):

```text
Maya and Omar both book R7 for 12-14 Nov at the same moment...
Maya: Accepted R101
Omar: Accepted R102
Confirmed reservations for R7 on 12-14 Nov: 2
Double booking! Both requests checked before either one saved.
```

What happened: both requests called `store.has_overlap(R7, 12–14)` while the store was still empty, so both
got "free" and both went on to save. The problem sits between `self.store.has_overlap(room, stay)` (check)
and `self.store.save(reservation)` (act) in `BookingService.reserve`; the half-second slow step only makes
that gap visible.

# P04 design notes

## Refactoring

A refactoring changes how the code is arranged (files, names, who depends on whom) but never what the app
does for a guest: same answers, same saved bookings, same messages.

Must stay the same:
- The tests from Step 2: all 6 still pass after every move.
- The demo output: the same nine lines as in P03.
- The race demo: still "Double booking!", because refactoring does not fix bugs.

## What our code breaks

- BookingService asks for exactly ReservationStore (D: dependency inversion).
  In P07 we would have to edit BookingService just to use a database.
- BookingService builds on exactly EmailSender (D and O): to send an SMS instead we would have to open and
  edit BookingService, and a test cannot hand it a sender that fails, so R6 could not be proven.
- (noted, not fixed) The slow step sits inside `reserve()`. It stays on purpose for the race demo.

## Proof

Run on the Step 6 commit (`c29e05a`, modules + protocols, before the fake sender and R6):

- Tests: `python -m unittest -v` → `Ran 6 tests in 0.000s` / `OK` (6 of 6 green).
- Demo: `python main.py` is the same as the P03 `python hotel_booking.py` output (`diff` prints nothing):

```text
Free rooms 12-14 Nov: R7, R8
Maya books R7 12-14 Nov: Accepted R101
Omar books R7 13-15 Nov: Unavailable
Nora books R7 14-16 Nov: Accepted R102
Omar books R8 15-15 Nov: InvalidDates
Free rooms 12-14 Nov: R8
Maya cancels R101: True
Free rooms 12-14 Nov: R7, R8
Confirmation emails sent: 2
```

- Race: still double-booked.

```text
Maya and Omar both book R7 for 12-14 Nov at the same moment...
Maya: Accepted R101
Omar: Accepted R102
Confirmed reservations for R7 on 12-14 Nov: 2
Double booking! Both requests checked before either one saved.
```

After Step 7 (fake sender, R6, SMS): the R6 test first ran red against the old `reserve`
(`ERROR: test_a_failed_confirmation_keeps_the_booking` / `RuntimeError: The mail server is down.` /
`FAILED (errors=1)`); after the `try/except` in `reserve` the run is `Ran 8 tests` / `OK`. The demo is still
identical to P03 and the race still prints "Double booking!". Adding `SmsNotificationSender` did not touch
`booking.py`: its only diff against `c29e05a` is the R6 change.

# P06 design notes

## Before

Run before moving anything (P05 code, unchanged since P04):

- Tests: `python -m unittest -v` → `Ran 8 tests in 0.002s` / `OK` (8 of 8 green).
- Demo: `python main.py` → the nine lines from P04, `Free rooms 12-14 Nov: R7, R8` … `Confirmation emails sent: 2`.
- Race: `python main.py --race` → `Confirmed reservations for R7 on 12-14 Nov: 2` / `Double booking! Both
  requests checked before either one saved.`

## Modules

| Module | Public contract (others may use) | Internal code (only the module, the wiring and the tests) |
|---|---|---|
| Rooms | Room, the room catalog promise (RoomCatalog) | InMemoryRoomCatalog |
| Reservations | BookingService, BookingResult, Reservation, DateRange, Guest, ReservationStatus, the store promise (ReservationStore) | InMemoryReservationStore |
| Payments | PaymentStatus, the payment service promise (PaymentService) | InMemoryPaymentService, PostgresPaymentService |
| Notifications | Confirmation, the notification sender promise (NotificationSender) | EmailNotificationSender, SmsNotificationSender |

Note from Step 2 (Python only): creating the empty package `hotel_booking/notifications/` next to the old
`hotel_booking/notifications.py` made the tests red at once, because Python imports the package before the
file of the same name:

```text
ImportError: cannot import name 'NotificationSender' from 'hotel_booking.notifications' (...\hotel_booking\notifications\__init__.py)
```

It went green again in Step 3, when the Notifications contract was written into the package and the old file
was deleted. Every later move was followed by `python -m unittest`: 8 tests, OK.

## Architecture rules

Checked by `lint-imports` (import-linter 2.16, contracts in `pyproject.toml`):

1. Reservations uses only the public contracts of other modules: BookingService may use the Notifications
   contract (Confirmation, NotificationSender), never the email sender.
2. Rooms does not depend on any other module: it knows nothing about reservations, money or messages.
3. Payments and Notifications do not depend on Reservations: the arrows point one way, from Reservations
   outwards, so there is no dependency circle.

## Broken on purpose

Prediction: rule 1 fails and names `reservations.booking` and `notifications.internal`. After adding
`from hotel_booking.notifications.internal import EmailNotificationSender` to
`hotel_booking/reservations/booking.py`, the 8 tests still passed (`OK`), and only `lint-imports` failed
(exit code 1):

```text
Reservations uses only the public contracts of other modules BROKEN
Rooms does not depend on any other module KEPT
Payments and Notifications do not depend on Reservations KEPT
...
hotel_booking.reservations is not allowed to import
hotel_booking.notifications.internal:

-   hotel_booking.reservations.booking -> hotel_booking.notifications.internal
(l.9)

Contracts: 2 kept, 1 broken.
```

Rule 1 failed and named `hotel_booking.reservations.booking` and `hotel_booking.notifications.internal`,
line 9. After removing the line: `Contracts: 3 kept, 0 broken.`

## After

- Tests: `python -m unittest -v` → `Ran 8 tests in 0.000s` / `OK`; `lint-imports` → `Contracts: 3 kept,
  0 broken.` (11 green checks).
- Demo: `python main.py` prints the same nine lines as in "Before" (`diff` of the two outputs is empty).
- Race: `python main.py --race` still prints `Confirmed reservations for R7 on 12-14 Nov: 2` and
  `Double booking!` (same as "Before"; P09 fixes it).

# P07 design notes

## API decisions

Contract: docs/openapi.yaml (3 operations, 5 error titles). Checked with `openapi-spec-validator
docs/openapi.yaml` → `docs/openapi.yaml: OK` (a local validator in the project's .venv, instead of
uploading the file to editor.swagger.io).

- Order of free rooms: the room number is text, so rooms come in text order and R10 comes before R7;
  "after" compares text the same way, so a client continues a page with `after=<last number>`.
- What a client compares: the `title` of an error (Unavailable, InvalidDates, UnknownRoom, InvalidRequest,
  NotFound). `detail` is a sentence for people and may be reworded at any time.
- Room type: not a fixed list in the contract. It is data from the rooms table (Standard, Deluxe today),
  so a new type is one new row, not a new API version.

## API tests

`test_api.py`, FastAPI's TestClient with the list store (no server, no database):

- Search: GET /rooms/availability?checkIn=2026-11-12&checkOut=2026-11-14 → 200 and the exact body with R7 and R8.
- Book, then book again: POST Maya R7 12–14 → 201 `{"id":"R101",...}`; POST Omar R7 13–15 → 409 Unavailable.
- Wrong dates: POST with checkOut = checkIn (R8 15–15) → 400 InvalidDates as application/problem+json.
- Cancel twice: POST Maya, DELETE /reservations/R101 → 204, again → 404 NotFound.

Run: `python -m unittest` → `Ran 12 tests in 0.123s` / `OK`, then `lint-imports` → `Contracts: 3 kept, 0 broken.`
(15 green). Changing the expected 409 to 201 made it red on purpose: `AssertionError: 201 != 409`,
`FAILED (failures=1)`; changed back, green again.

Before PostgreSQL (list store, Step 5): Maya booked R7 (201 R102), I stopped the app and started it again, and the
search answered R7 and R8 free (`"rooms":[{"number":"R7",...},{"number":"R8",...}]`): the booking was lost with
the app's memory.

## After

- Checks: `python -m unittest -v` → `Ran 12 tests in 0.118s` / `OK`, and `lint-imports` → `Contracts: 3 kept,
  0 broken.` (15 green). `--demo` prints the same nine lines as P06; `--race` still ends with
  `Double booking!` (P09 fixes it).
- The seven requests against PostgreSQL (docs/api-check.md): all seven answers exactly as the contract says
  (200 R7+R8, 201 R101, 409 Unavailable, 400 InvalidDates, 200 R8 only, 204, 404 NotFound).
- Restart check: Maya booked again (201 R102), I stopped and restarted the app, and the search answered only R8
  free. psql shows `R101 | Maya | R7 | ... | Cancelled` and `R102 | Maya | R7 | ... | Confirmed`.
- The database keeps two rules by itself: a second R101 gave `duplicate key value violates unique constraint
  "reservations_pkey"`, and a 15–15 Nov row gave `violates check constraint "reservations_check"`.
- Local difference: port 5432 is taken on this laptop, so PostgreSQL is published on 15432 and the app runs with
  `HOTEL_DB_PORT=15432`.

# P08 design notes

## Cache rule

Booking and cancelling never read the cache: BookingService asks PostgreSQL, the source of truth. Only the
free-room search reads Redis.

## After

- Checks: `python -m unittest -v` → `Ran 14 tests in 0.314s` / `OK`; `lint-imports` → `Contracts: 3 kept,
  0 broken.` (17 green). `--demo` prints the same nine lines; `--race` still ends with `Double booking!`.
- Measurements (docs/cache-experiment.md): no cache 2,000 database queries, average 5.6 ms, p95 10.5 ms;
  cache-aside 2 queries, 999 hits, average 2.0 ms, p95 4.2 ms. A last run at the end gave the same counts and
  average 3.4 ms, p95 5.8 ms: the times move from run to run on this laptop, the counts do not.
- Stale result and its fix: before invalidation the search still listed R7 after Maya booked it (Omar still
  got 409 from PostgreSQL); with `INCR availability:version` after every 201/204 the next search answered R8 only.
- Local difference: Redis is published on 16379 (6379 is taken here), so the app runs with HOTEL_REDIS_PORT=16379.

# P09 design notes

## Where the booking rule lives

- PostgreSQL keeps it: the exclusion constraint `reservations_no_overlap` (db/init.sql). The pre-check in
  `reserve()` stays in front for the ordinary case; `OverlapRejected` from `save` gives the same Unavailable
  (409). Decision and costs: docs/adr-003-booking-concurrency.md; trace and measurements: docs/interleaving.md.
- The store contract gained `next_reservation_id()` (PostgreSQL: the sequence `reservation_ids`; list store:
  a counter under its lock) and the promise that `save` raises `OverlapRejected` instead of writing an overlap.
- The PostgreSQL store maps only SQLSTATE 23P01 on `reservations_no_overlap`; the INSERT runs in a savepoint
  so the request's transaction can still commit after a refusal.
- `HOTEL_SLOW_STEP` (seconds between check and save) and `HOTEL_PORT` are read in main.py only; the slow
  step is for the race tool on this laptop, never anywhere else.
- The guard table of Steps 5 and 6 was dropped again; it never reached db/init.sql.

## After

- Checks: `python -m unittest` -> `Ran 16 tests` / `OK`; `lint-imports` -> `Contracts: 3 kept, 0 broken.`
  (19 green). `--demo` prints the same nine lines; `--race` now ends with `Only one guest has R7.`
- `python tools/race_http.py` (one instance) and `python tools/race_http.py http://localhost:5081` (two
  instances): one 201 and one 409 each time; psql shows one Confirmed reservation of R7 for 12-14 Nov.
- A direct INSERT in psql is refused by `reservations_no_overlap`.
- My running database was not recreated: it keeps the P07/P08 rows, the cancelled race rows and the gaps
  in the ids. The constraint, the extension and the sequence were added with psql; a fresh database built
  from db/init.sql (a throwaway `initcheck` database in the same container, dropped afterwards) gave
  nextval 101, refused an overlapping 13-15 Nov insert and accepted Nora's 14-16 Nov.
- Local difference, as before: PostgreSQL on 15432 and Redis on 16379 (HOTEL_DB_PORT, HOTEL_REDIS_PORT).


# P12b design notes

- A booking now takes a deposit of 120 EUR a night from a second PostgreSQL (the payments database). The two
  databases commit on their own, so P12b commits them with two-phase commit, with the app as coordinator
  (`docs/two-databases.md`, `docs/adr-007-two-phase-commit.md`).
- This replaces the 30% deposit rule in `docs/contexts.md` (rule 6) for now; P17 may bring it back.

## After

Run on 7 December 2026 against my running lab (the `hotel-booking` Compose project, its 15 November volume),
not a throwaway one. `python main.py` with HOTEL_DB_PORT=15432, HOTEL_REDIS_PORT=16379, HOTEL_PAYMENTS_PORT=5434.

- Upgrade of the existing volume. Before: 19 reservations, only `rooms` and `reservations` (P11 and P12 had
  never been run on this volume). I ran `docker compose up -d --wait db cache`, then the psql lines for
  `p11-idempotency.sql`, `p12-replication.sql` and `p12b-decisions.sql`, then `docker compose up -d payments`
  and `docker compose up -d replica` (a new replica volume, copied from the primary). After: still 19
  reservations, `decisions` empty, `max_prepared_transactions` 10 on db, replica and payments, accounts
  ali 100.00 and maya, nora, omar 500.00, `pg_is_in_recovery()` t on the replica, `pg_stat_replication`
  `hotel_replica streaming async`.
- My lab already held Nora's R8 20-22 Nov (R103) and Maya's R7 12-14 Nov (R122), so `nora-r8.json` and
  `ali-r7.json` would answer 409 before any deposit. I used Nora R8 24-26 Nov and Ali R7 16-18 Nov instead.
- Nora R8 24-26 Nov, key live-nora-1 -> 201 R124; Nora 500.00 -> 260.00; `decisions` R124=commit.
  Ali R7 16-18 Nov -> 402 DepositDeclined (240 > 100); Ali stays 100.00, no payment row.
- `docker compose stop payments`, then `maya-r8.json` with key live-maya-1 -> 503 NotBooked in 2.09 s.
  `/stats` notificationsAccepted 1 before and 1 after: no confirmation for a booking that was not made.
  No prepared transaction left, no `idempotency_keys` row for live-maya-1.
- Payments still stopped: `DELETE /reservations/R122` -> 204 (it also frees R7 12-14 Nov for the race), and
  the replay of key live-nora-1 -> 201 R124 again with no new deposit. Cancel and replay never needed payments.
- `docker compose start payments`, the same key live-maya-1 -> 201 R127; Maya 500.00 -> 260.00.
- `HOTEL_SLOW_STEP=1` and `python tools/race_http.py`: Maya 201 R128, Omar 409 Unavailable. Payments has one
  new row (R128 maya 240.00); Maya 260.00 -> 20.00, Omar stays 500.00: his deposit was rolled back with his
  booking.
- After every case: `pg_prepared_xacts` 0 on both servers. `decisions` holds R124, R127 and R128, all
  commit: one row per 201 that took a deposit. The replica shows the same 22 reservations.
- Checks: `python -m unittest` -> `Ran 47 tests` / `OK`; `lint-imports` -> `Contracts: 3 kept, 0 broken.`
- Local difference: on this laptop a connection to `localhost` tried `::1` first and hung, so main.py now
  connects to the primary, the replica and Redis on 127.0.0.1 (the payments connections already did).

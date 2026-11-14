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

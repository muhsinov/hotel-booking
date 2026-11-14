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

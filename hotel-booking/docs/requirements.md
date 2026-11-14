# Requirements: hotel booking app, version 1

Dates use the half-open rule: the check-in night counts, the check-out day does not.
Not in version 1: prices, payments, invoices, logins, housekeeping.

## R1 · Search
A guest or receptionist can list the rooms that are free for given dates.
Check: empty hotel, 12–14 November → R7, R8.
Proof: Free rooms 12-14 Nov: R7, R8

## R2 · Book
A guest or receptionist can book a free room. The app answers with a reservation id.
Check: Maya books R7 for 12–14 November → Accepted R101.
Proof: Maya books R7 12-14 Nov: Accepted R101

## R3 · No clash
A room never has two Confirmed bookings on the same night. Check-out must be after check-in.
Check: Omar asks for R7 on 13–15 → Unavailable. 15–15 → InvalidDates.
More examples:
- Maya R7 12–14 → Confirmed (already booked: nights of the 12th and 13th)
- Omar R7 13–15 → Unavailable (night of the 13th is Maya's)
- Nora R7 14–16 → Accepted (no shared night; Maya checks out on the 14th)
- R8 is booked for 20–22 Nov. Lena asks for R8 22–24 → Accepted (no shared night; check-out day 22 is free)
- R8 is booked for 20–22 Nov. Timur asks for R8 19–21 → Unavailable (night of the 20th is shared)
Proof: Omar books R7 13-15 Nov: Unavailable
Proof: Omar books R8 15-15 Nov: InvalidDates

## R4 · Cancel
A booking can be cancelled. It is kept as Cancelled and no longer blocks the room.
Check: Maya cancels R101 → R7 is free again for 12–14.
Proof: Maya cancels R101: True, then Free rooms 12-14 Nov: R7, R8

## R5 · View
A booking can be looked up by its id.
Check: R101 → Maya, R7, 12–14 November, Confirmed.
Proof: no demo line prints R101 directly; `BookingService.find("R101")` returns it and the demo uses the
same lookup in `cancel("R101")` → `Maya cancels R101: True`. Since P04 the test
`test_a_failed_confirmation_keeps_the_booking` also looks R101 up by id (`store.find("R101")`).

## R6 · Failed message
If the confirmation cannot be sent, the booking stays saved and Accepted, and the failure is reported.
Check: the sender fails ("The mail server is down.") → Maya still gets Accepted R101, R101 is stored, the
result says `notification_failed`, and Omar is refused R7 13–15 because R101 still blocks it.
Proof: `test_a_failed_confirmation_keeps_the_booking` — red (ERROR, RuntimeError) before the change in
`reserve`, green after it (8 tests OK).

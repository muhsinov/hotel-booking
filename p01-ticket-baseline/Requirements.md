# Ticket requirements and rules

Evidence label for everything in this file: **proposed** (nothing has been built or run).

## Three functional needs

| # | Need | Start | Customer action | Visible result | Saved-data change |
| --- | --- | --- | --- | --- | --- |
| F1 | See availability | Saturday has 12 confirmed bookings of 20 | Emma opens Saturday | "8 tickets left" | none (still 12) |
| F2 | Book one ticket | Saturday has 12 of 20; Emma has no Saturday booking | Emma taps Book | "Confirmed, booking B17" | one Emma/Saturday booking added; total 13 |
| F3 | Check saved status | B17 exists for Emma | Emma closes the app and reopens My bookings | "B17, Saturday, Confirmed" | none (still 13, no new booking) |

## Booking rules

**R1 Capacity.** For one concert, confirmed bookings must never exceed its capacity (20).

**R2 One per customer.** A customer has at most one confirmed booking per concert. A repeated
request for the same customer and concert returns the existing booking instead of adding one.

### Our sold-out example

- Start: Saturday has 20 confirmed bookings for 20 tickets.
- Action: Omar taps Book for Saturday.
- Message: "Sold out".
- Saved count: still 20; no booking for Omar is saved.

### Our duplicate example

- Start: Emma already has B17 for Saturday.
- Action: the app is slow and Emma taps Book a second time.
- Message: "You already have booking B17".
- Saved count: unchanged; still exactly one Emma/Saturday booking.

### Overlapping requests (stated, not yet solved)

Start with 19 of 20. Alex and Emma tap Book at the same moment. Exactly one is confirmed, the other sees
Sold out, the total is 20. We state the required result only; the protection mechanism comes in later
practices.

## Three quality concerns

| Concern | Condition | Required outcome | Proposed check |
| --- | --- | --- | --- |
| Correctness under overlap | two or more customers request the last ticket at once | never more than 20 confirmed; every other request sees Sold out | later: fire parallel requests at a test build and count saved rows |
| Honest result after a lost reply | booking saved, but the reply never reaches the phone | customer sees "checking your booking" and finds B17 in My bookings | later: drop the response in a test and check My bookings |
| Accessibility | customer uses the keyboard only | can reach Book, activate it and read the result | later: keyboard-only walkthrough |

Numeric targets (response time, number of simultaneous customers): **to agree** with the teacher/Claire;
not measured today.

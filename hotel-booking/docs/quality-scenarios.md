# Quality scenarios

## Stakeholders

| Who | What they care about |
|---|---|
| Guest | Finds a free room quickly; never loses a booking |
| Receptionist | Never promises one room twice; can cancel at the desk |
| Hotel manager (domain expert) | Knows the rules; wants deposits and SMS soon |
| Development team | Can change one area without breaking the others |
| Email/SMS and payment providers | Outside systems that can be slow or down |

## S3 · Availability: a failed message keeps the booking

| Part | S3 |
|---|---|
| Source | The email provider |
| Stimulus | It stops answering |
| Environment | For 10 minutes, during normal bookings |
| Artifact | BookingService.reserve and the notification sender |
| Response | Every valid booking is still Accepted and saved; the failed message is reported |
| Measure | 0 lost bookings; every failed message is counted |
| Checked in | P04 (R6 test, done) and P10 |

## S1 · Performance: searching free rooms

| Part | S1 |
|---|---|
| Source | 200 guests |
| Stimulus | They search free rooms for 12–14 Nov |
| Environment | All 200 searches arrive within one minute, normal load |
| Artifact | The free-room search, BookingService.find_free_rooms |
| Response | Every guest gets the correct list of free rooms |
| Measure | p95 response time ≤ 1 second (190 of 200 searches answer within 1 s) |
| Checked in | P08 (cache) and P23 (load test) |

## S2 · Data integrity: two guests, one room, the same moment

| Part | S2 |
|---|---|
| Source | 100 pairs of guests |
| Stimulus | Both guests of a pair book the same room for the same nights at the same moment |
| Environment | Normal operation, requests truly in parallel |
| Artifact | BookingService.reserve and the reservation store |
| Response | One guest of each pair gets Accepted, the other Unavailable |
| Measure | Exactly 1 Confirmed reservation per pair; 0 double bookings out of 100 pairs |
| Checked in | P09 (race tool, one pair per run: before the constraint every run double-booked; after it, one 201 and one 409 with one and with two instances. The 100-pair run is not done yet) |

## S4 · Security: reading another guest's reservation

| Part | S4 |
|---|---|
| Source | A signed-in guest |
| Stimulus | The guest tries to read a reservation that belongs to another guest |
| Environment | 100 attempts, with guessed ids such as R101, R102 … |
| Artifact | The "view a booking" lookup, BookingService.find |
| Response | Every attempt is refused; no data of the other guest is shown |
| Measure | 0 of 100 reservations shown to the wrong guest |
| Checked in | P21 |

## S5 · Modifiability: adding SMS confirmations

| Part | S5 |
|---|---|
| Source | The hotel manager |
| Stimulus | Asks for SMS confirmations as well as email |
| Environment | During development, the app already in use |
| Artifact | The notification senders and BookingService |
| Response | SMS is added as a new sender; BookingService is not edited |
| Measure | 0 edits to BookingService; at most 2 files change |
| Checked in | P04 (SMS sender, done: notifications.py and the test file changed, booking.py not) |

## S6 · Sustainability: energy per search

| Part | S6 |
|---|---|
| Source | The development team |
| Stimulus | Makes a change to the free-room search (for example a cache) |
| Environment | The same 1,000 completed searches, before and after the change, on the same server |
| Artifact | The free-room search and the server it runs on |
| Response | The same correct answers, using less energy |
| Measure | At least 20% fewer watt-hours per 1,000 completed searches |
| Checked in | P08 and P24 |

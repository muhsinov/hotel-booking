# Hotel contexts

## Words

| Word | Meaning here | Name in our code |
|---|---|---|
| Stay | Check-in to check-out, half-open: 12–14 Nov = the nights of the 12th and 13th | DateRange (check_in, check_out) |
| Reservation | Guest + room + stay + status, with an id such as R101 | Reservation (id, guest, room, stay, status) |
| Confirmed | The room is promised to this guest for these nights | ReservationStatus.CONFIRMED |
| Guest | The person who books: Maya, with an email address for the confirmation | Guest (name, email) |
| Room | One room the hotel sells, known by its number: R7, R8 | Room (number, type) |
| Room type | The kind of room: Standard (R7) or Deluxe (R8) | Room.type |
| Nightly price | What one night in a room costs; Deluxe costs more than Standard | not in code yet |
| Out of service | The room is not offered for some nights, e.g. R8 is repaired next week | not in code yet |
| Cancelled | The promise is withdrawn; the nights are free again, the reservation is kept | ReservationStatus.CANCELLED |
| Book | Ask for a room for a stay; the answer is Accepted, Unavailable or InvalidDates | BookingService.reserve(guest, room, stay) |
| Cancel | Withdraw a reservation by its id, e.g. Maya cancels R101 | BookingService.cancel(reservation_id) |
| Free rooms | The rooms with no Confirmed reservation sharing a night of the stay | BookingService.find_free_rooms(stay) |
| Deposit | 30% of the stay's price, taken when the guest books | not in code yet |
| Paid | The deposit was taken successfully | not in code yet |
| Declined | The payment provider refused the deposit | not in code yet |
| Confirmation message | The email or SMS telling the guest the booking is confirmed | NotificationSender.send_confirmation(reservation) |
| Sent | The confirmation message reached the provider | not in code yet |
| Failed | The confirmation message could not be sent; the booking stays (R6) | not in code yet (today only BookingResult.notification_failed) |

## Rooms

Job: knows which rooms the hotel sells.

| Word | Meaning here |
|---|---|
| Room | One room the hotel sells, known by its number: R7, R8 |
| Room type | Standard or Deluxe |
| Nightly price | What one night in the room costs; depends on the room type |
| Out of service | The room is not offered for these nights (repairs) |

Rules this context owns:
- A room that is out of service is not offered to guests.
- The nightly price depends on the room type (Deluxe costs more than Standard).

Needs from other contexts: nothing.
Tells other contexts: nothing; it only answers "which rooms exist?" (asked by Reservations).

## Reservations

Job: decides whether a guest gets a room for some nights, and keeps every reservation.

| Word | Meaning here |
|---|---|
| Stay | Check-in to check-out, half-open: 12–14 Nov = the nights of the 12th and 13th |
| Reservation | Guest + room number + stay + status, with an id such as R101 |
| Confirmed | The room is promised to this guest for these nights |
| Cancelled | The promise is withdrawn; the nights are free again |
| Guest | The person who books, with the email address for the confirmation |
| Book | Ask for a room for a stay: Accepted, Unavailable or InvalidDates |
| Cancel | Withdraw a reservation; it is kept as Cancelled |
| Free rooms | Rooms with no Confirmed reservation that shares a night of the stay |

Rules this context owns:
- A room never has two Confirmed reservations that share a night.
- Check-out must be after check-in.
- Cancelling a reservation frees its nights for new bookings.

Needs from other contexts: the list of rooms (Rooms); from P17, a deposit taken (Payments).
Tells other contexts: ReservationConfirmed (Notifications).

## Payments

Job: takes deposits and records whether they were paid.

| Word | Meaning here |
|---|---|
| Deposit | 30% of the stay's price, taken when the guest books |
| Paid | The deposit was taken successfully |
| Declined | The payment provider refused the deposit |

Rules this context owns:
- The deposit is 30% of the stay's price.
- Only a Paid deposit can be refunded.

Needs from other contexts: the nightly price (Rooms), to work out the amount.
Tells other contexts: nothing; it answers Paid or Declined when Reservations asks for a deposit.

## Notifications

Job: tells guests what happened, by email or SMS.

| Word | Meaning here |
|---|---|
| Confirmation message | The email or SMS telling the guest the booking is confirmed |
| Sent | The message reached the email or SMS provider |
| Failed | The message could not be sent |

Rules this context owns:
- A failed message is recorded as Failed and never changes the reservation (R6).

Needs from other contexts: nothing; it only listens to ReservationConfirmed.
Tells other contexts: nothing.

## Same word, different meaning

| Word | Rooms | Reservations | Payments | Notifications |
|---|---|---|---|---|
| Status | In service / out of service | Confirmed / Cancelled | Paid / Declined | Sent / Failed |
| Room | R8 itself: Deluxe, its nightly price, whether it is out of service | Only the number R8 written on a reservation | Not used | Words in the message text: "Room R8" |
| Cancel | Take a room off sale | Withdraw a reservation; its nights become free | Refund a deposit | Not used |

If Notifications could set a reservation's status to Failed, one failed email would overwrite Confirmed:
Maya would lose R7 for 12–14 Nov, Omar could then book the same nights, and rule R6 (a failed message keeps
the booking) would be broken.

## Rule owners

| Card | Rule | Owner | Why this owner |
|---|---|---|---|
| 1 | A room never has two Confirmed reservations that share a night. | Reservations | It keeps every reservation of the room, so it can check them all together. |
| 2 | Check-out must be after check-in. | Reservations | The stay is its word, and it refuses wrong dates before anything is saved. |
| 3 | Cancelling a reservation frees its nights for new bookings. | Reservations | It keeps the status; only Confirmed reservations block a room, Cancelled ones do not. |
| 4 | A room that is out of service is not offered to guests. | Rooms | It knows which rooms are on sale and when. |
| 5 | The nightly price depends on the room type (Deluxe costs more than Standard). | Rooms | It keeps each room's type and price. |
| 6 | The deposit is 30% of the stay's price. | Payments | Money rules belong to Payments; it asks Rooms for the nightly price. |
| 7 | Only a Paid deposit can be refunded. | Payments | It keeps the payment status (Paid / Declined). |
| 8 | A failed message is recorded as Failed and never changes the reservation. | Notifications | It keeps the message status; it never touches the reservation (R6). |

## Between contexts

### Reservations → Notifications: ReservationConfirmed (event)

Sent when: a reservation is saved as Confirmed.

Fields:
- reservation_id: R101
- guest_email: maya@example.com
- room_number: R7
- check_in: 2026-11-12
- check_out: 2026-11-14

Reservations does not wait for an answer. A failed message never changes R101 (rule R6).

Never crosses: Reservations' list of reservations. Notifications never reads it.

### Reservations → Rooms: which rooms exist? (question)

Sent when: a guest searches free rooms or books (Reservations needs the rooms it may promise).

What Reservations sends: nothing but the question (later also the stay, so Rooms can leave out rooms that
are out of service for those nights).

The answer and its fields:
- room_number: R7, R8
- room_type: Standard, Deluxe

Never crosses: reservations, guests and stays. Rooms never learns who booked a room.

### Reservations → Payments: take a deposit (question, from P17)

Sent when: a guest books and the hotel asks for a deposit (from P17).

What Reservations sends:
- reservation_id: R101
- amount: 30% of the stay's price (Payments checks it against the nightly price from Rooms)

The answer and its fields:
- status: Paid or Declined

Never crosses: card numbers and the payment provider's data stay in Payments; Payments never reads or
changes the reservation list.

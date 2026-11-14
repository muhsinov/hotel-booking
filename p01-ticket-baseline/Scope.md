# Ticket-app project scope

Fictional brief: concert organiser Claire takes ticket requests through chat messages and cannot keep an
accurate list of who actually has a ticket. We plan a small app that replaces the messages.

Classroom assumptions: 20 unnumbered tickets per concert, one ticket per customer per concert,
no payment in version one.

## Problem in our words

Customers (Alex, Emma) need an honest answer to "do I have a ticket?", and that answer must still be
true when they come back later. Claire needs one saved list of confirmed bookings she can trust at the door.

## First three actions (version one)

1. See a concert and how many tickets are still available.
2. Request one ticket and get a clear result: Confirmed (with a reference) or Sold out.
3. Reopen "My bookings" and find the saved booking again.

## People and needs

| Person | Action | Result they need |
| --- | --- | --- |
| Customer Alex / Emma | taps Book for Saturday | Confirmed + booking reference, or Sold out; never a vague error |
| Organiser Claire | opens Saturday's entry list | exactly the saved confirmed bookings, no phantom or missing rows |
| Support worker Daniel | looks up booking B17 after a customer complaint | the saved booking and its email status, without creating a new booking |

## Later decisions (not in version one)

- Payment: excluded.
- Cancellation: excluded until Claire agrees a policy.
- Waiting list: excluded until Claire agrees a policy.
- Numbered seats and several tickets per customer: excluded.

## Unanswered questions and who can answer

| Question | Why it matters | Owner | Status |
| --- | --- | --- | --- |
| If cancellation is added, does the freed ticket go back on sale at once or to a waiting list first? | Changes how capacity is counted after a cancellation | Claire | unresolved |
| Is "one ticket per customer" permanent, or only for version one? | A multi-ticket feature needs a different duplicate rule | Claire | unresolved |
| How late before the concert can someone still book? | Decides when Book must be refused even if tickets remain | Claire | unresolved |

# P01 · Student worksheet (my answers)

The shared plan is in the other files of this folder; this sheet holds the individual fields and links.

## Programming example

`check_capacity(confirmed, capacity)` returns `True` while `confirmed < capacity`; the booking code calls it
before saving. Object/class example: a `Booking` class that keeps customer, concert, reference and status
together.

## SQL starting point

Look in the bookings table for the row whose customer is Alex and whose concert is Saturday, e.g.
`SELECT * FROM bookings WHERE customer = 'Alex' AND concert = 'Saturday';` (exact syntax still to practise).

## Computer starting point

Working data lives in the program's memory while it runs; anything not yet saved to a file or database is
lost when the app closes or crashes.

## Personal learning goal

How does a running program keep temporary data before saving it, and how do two overlapping requests avoid
both taking the last ticket?

## People, needs and first-version scope

See [Scope.md](Scope.md) (people table and version-one boundary).

## Unresolved policies

See [Scope.md](Scope.md#unanswered-questions-and-who-can-answer). Owner of every policy question: Claire.

## Three functional needs

See [Requirements.md](Requirements.md#three-functional-needs) (F1–F3).

## Booking rules

See [Requirements.md](Requirements.md#booking-rules) (R1 capacity, R2 one per customer, sold-out example).

## Three quality concerns

See [Requirements.md](Requirements.md#three-quality-concerns). Numeric targets: to agree.

## Context sketch

See [Context.md](Context.md).

## Five business terms

See [Glossary.md](Glossary.md).

## Team responsibilities

See [Team.md](Team.md).

## Tool-access checklist

See [Tool-access.md](Tool-access.md) (observed on this laptop).

## Peer feedback and limits

TODO (needs another pair): ask another pair to review one requirement and record the sentence before and
after their feedback, why it changed, the evidence label and one limitation. Not done: no second pair was
available when this was written.

## Individual reflection

See [reflections/Umarxon.md](reflections/Umarxon.md) (draft to personalise).

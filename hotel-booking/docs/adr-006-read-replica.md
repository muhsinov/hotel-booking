# ADR-006 · Route ordinary reads to a replica

## Context

Availability cache misses and reservation lookups compete with booking writes for primary database capacity. A read replica absorbs read traffic, but replay can be behind when a guest refreshes just after booking.

## Decision

Run a PostgreSQL 18 physical standby. Use asynchronous streaming so the primary can confirm a booking while the standby is offline. All writes and their overlap and idempotency checks go to the primary. Uncached reads normally go to the standby. Connection failures and selected transient read errors, including recovery conflicts, fall back to the primary.

A successful booking or cancellation sets the `hotel-wrote-at` cookie. For five seconds the same client's database reads go to the primary. `GET /reservations/{id}` always reads a database and returns the room, dates and status. Availability still asks Redis first and labels a database read using `Hotel-Read-From`. Redis hits omit the header.

## Consequences

The time window comfortably covered the lag indication observed under the local burst. Five seconds is a heuristic based on this lab. A lag spike can outlast it, and a second device has its own cookie. The cookie is an unsigned routing hint in the local API. A client able to supply a fresh timestamp can select the primary. The reservation endpoint omits names and email addresses. A public booking lookup would also require authorization.

An availability read from behind the primary may populate Redis with an older answer for up to 30 seconds. The cookie chooses the database on a cache miss. Confirming the booking still checks the primary, which can refuse a stale result with 409.

The standby connection and statement timeouts handle connection failures and explicit server-side timeouts. A silent break on an established network connection can outlast these settings. A long standby outage may invalidate its slot after the primary passes the WAL retention limit at a checkpoint.

## Rejected

- Sending every read to the primary gives immediate visibility at the cost of sharing write capacity.
- Synchronous apply makes booking wait for the replica. The lab reproduced that wait and the client timeout.
- Carrying a WAL position per client gives a more precise read-your-writes rule and would require tracking the write position and comparing it with replay on each routed read.

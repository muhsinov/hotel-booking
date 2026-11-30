# ADR-005 · Make a booking safe to retry

## Context

A network timeout leaves the guest unsure whether her reservation committed. Before this change, an identical retry could receive 409 because the first HTTP request had already booked the room. The P09 overlap constraint still guards room inventory.

## Decision

A client may supply a fresh `Idempotency-Key` for each booking intent and reuse it for retries of that intent. PostgreSQL claims the key using its primary key and `INSERT … ON CONFLICT DO NOTHING`. At Read Committed, a conflicting request waits for the first transaction and then reads the committed result in a separate statement. The claim, reservation and saved result use the same session and commit together.

The request signature is a SHA-256 digest of the five booking fields in fixed order. Replays return the original 201 body and skip confirmation and cache invalidation. Reuse with a different signature returns 422. A request that cannot create a booking releases its claim. A reservation insert that PostgreSQL aborts with a deadlock is retried once at a fresh savepoint. Clients without a key follow the usual booking path.

The retry helper retries uncertain connection failures, timeouts and HTTP 503. It uses full jitter with a ceiling of 100, 200, 400 and 800 ms, a deadline for starting another attempt and up to five attempts. The retry tool reuses the original key and request bytes and caps each socket timeout at the remaining budget.

## Consequences

On 30 November 2026, two concurrent local HTTP requests using the same key returned identical 201 responses for R164. The same key with another room gave 422. After a connection was closed without reading the response, PostgreSQL showed R165 and the retry returned that same booking. PostgreSQL showed two rows for those two booking intents. A new key and a keyless request also returned 201, and the four unique bookings queued four confirmations.

The table adds storage and database work to keyed requests. It retains successful keys for this lab. A real retention policy needs to cover the supported retry window. The in-memory notification queue still has a loss window after commit. Keys correlate attempts in this local lab and do not establish guest identity.

## Rejected

- A browser-only retry cannot determine whether a timed-out request committed.
- A process-local map loses claims on restart and cannot coordinate separate app instances.
- Redis and PostgreSQL would need coordination to avoid a durable booking paired with a missing claim.
- Hashing without a client key would merge separate booking attempts that happen to have identical fields.

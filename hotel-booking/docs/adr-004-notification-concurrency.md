# ADR-004 · Send confirmations from a bounded queue

## Status

Accepted for P10.

## Context

The HTTP path used to wait for the email sender. A simulated one-second send added about one second to a successful booking. Confirmation delivery can follow the database commit.

## Decision

After each successful commit, hand the confirmation to an in-memory FIFO queue. Use one worker and ten waiting slots by default. Refuse new jobs when full, record refusals in `/stats`, and drain accepted work on graceful shutdown. The booking keeps its 201 response when the queue is full. `notificationFailed` describes synchronous errors. Background delivery errors are logged without guest data.

## Alternatives

- Inline sending makes the guest wait for an independent side effect.
- A thread per job can grow with the request burst.
- A task group inside a request still waits for its child tasks before exiting.
- A pipeline adds stages to a single delivery step.
- An actor system adds message routing and supervision to one local queue with one owner.

## Consequences

Booking responses remained under 49 ms in the two queued bursts. In the bounded run, 19 of 30 confirmations were refused. Killing the process can lose queued work, and the queue metrics describe each app instance. A completed job is a finished delivery attempt.

## When to revisit

Use a transactional outbox when confirmations must survive a crash or frequent refusals become unacceptable. Reassess worker capacity if the provider's measured throughput falls behind normal booking traffic.

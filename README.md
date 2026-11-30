# Advanced Software Design & Architecture: practice work

Practices P01-P11 of the course, group 23-309 SW, done in Python.

| Folder | Practices | What is in it |
|---|---|---|
| `p01-ticket-baseline/` | P01 | The team baseline: context, scope, requirements, glossary, ADR-000, evidence |
| `p02-os-lab/` | P02 | The OS process lab: starter programs, worksheet, real run output (see its README) |
| `hotel-booking/` | P03-P11 | One hotel booking app, built up practice by practice |

## hotel-booking

A modular monolith (Rooms, Reservations, Payments, Notifications) with a FastAPI HTTP API, PostgreSQL and
Redis. The booking rule (a room never has two Confirmed reservations sharing a night) is enforced by a
PostgreSQL exclusion constraint.

```bash
cd hotel-booking
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt     # Windows; on Linux/macOS: .venv/bin/pip
docker compose up -d                              # PostgreSQL on 15432, Redis on 16379
HOTEL_DB_PORT=15432 HOTEL_REDIS_PORT=16379 python main.py     # API on http://localhost:5080
python -m unittest
lint-imports                                      # 3 module contracts
python main.py --demo                             # the requirement examples, in memory
python main.py --race                             # two guests, one room, in memory
python tools/race_http.py                         # the HTTP race (P09): start the API with HOTEL_SLOW_STEP=1 first
python tools/burst.py                             # inspect the confirmation queue (P10)
python tools/retry_booking.py docs/requests/maya-r7.json --key my-booking-key
```

For a database volume created before P11, run the additive migration after `docker compose up -d`:

```bash
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U hotel -d hotel -f /docker-entrypoint-initdb.d/p11-idempotency.sql
```

Docs are in `hotel-booking/docs/`: requirements, quality scenarios, contexts, design notes, ADR-001
(modular monolith), ADR-002 (Redis cache), ADR-003 (booking concurrency), the OpenAPI contract, the
capacity estimate, the cache experiment, the race interleaving, the P10 queue trace and ADR-004,
and ADR-005 for safe retries.

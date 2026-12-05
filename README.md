# Advanced Software Design & Architecture: practice work

Practices P01-P12 of the course, group 23-309 SW, done in Python.

| Folder | Practices | What is in it |
|---|---|---|
| `p01-ticket-baseline/` | P01 | The team baseline: context, scope, requirements, glossary, ADR-000, evidence |
| `p02-os-lab/` | P02 | The OS process lab: starter programs, worksheet, real run output (see its README) |
| `hotel-booking/` | P03-P12 | One hotel booking app, built up practice by practice |

## hotel-booking

A modular monolith (Rooms, Reservations, Payments, Notifications) with a FastAPI HTTP API, a PostgreSQL
primary and read replica, a second PostgreSQL for the guests' deposits, and Redis. The PostgreSQL exclusion constraint prevents two Confirmed reservations
from sharing a night in the same room.

```powershell
cd hotel-booking
python -m venv .venv
./.venv/Scripts/Activate.ps1
python -m pip install -r requirements.txt
docker compose up -d                              # primary 15432, replica 5433, payments 5434, Redis 16379
$env:HOTEL_DB_PORT = "15432"
$env:HOTEL_PAYMENTS_PORT = "5434"
$env:HOTEL_REDIS_PORT = "16379"
python main.py                                    # API on http://localhost:5080
```

For an existing volume, run these commands in place of `docker compose up -d`. The migrations preserve current bookings. A fresh volume runs all three automatically.

```powershell
docker compose up -d --wait db cache
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U hotel -d hotel -f /docker-entrypoint-initdb.d/p11-idempotency.sql
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U hotel -d hotel -f /docker-entrypoint-initdb.d/p12-replication.sql
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U hotel -d hotel -f /docker-entrypoint-initdb.d/p12b-decisions.sql
docker compose up -d payments
docker compose up -d --force-recreate replica     # a running replica keeps max_prepared_transactions=0 and pauses replay without this; the volumes stay
```

From the same directory, use a second terminal with the virtual environment active to run the checks and lab clients.

```powershell
python -m unittest
lint-imports                                      # 3 module contracts
python main.py --demo                             # the requirement examples, in memory
python main.py --race                             # two guests, one room, in memory
python tools/race_http.py                         # the HTTP race (P09): start the API with HOTEL_SLOW_STEP=1 first
python tools/burst.py                             # inspect the confirmation queue (P10)
python tools/retry_booking.py docs/requests/maya-r7.json --key my-booking-key
python tools/commit_cost.py                       # what two-phase commit costs (P12b), on scratch tables
```

Docs are in `hotel-booking/docs/`: requirements, quality scenarios, contexts, design notes, ADR-001
(modular monolith), ADR-002 (Redis cache), ADR-003 (booking concurrency), the OpenAPI contract, the
capacity estimate, the cache experiment, the race interleaving, the P10 queue trace and ADR-004,
ADR-005 for safe retries, the P12 replica lag measurements and ADR-006, and for P12b the half-finished booking traced by hand (`two-databases.md`), the cost of two-phase commit and ADR-007.

The diagrams from `hotel-booking/docs/diagrams.drawio` (P03-P06) are also on Miro: [Hotel Booking - Diagrams (P03-P06)](https://miro.com/app/board/uXjVEGMMG3Q=/)

"""P09 - Hotel booking as a web app on http://localhost:5080 (HOTEL_PORT changes the port).

This file is the wiring (composition root): the only app file that names internal classes.
It picks the room catalog, the store and the sender and passes them into BookingService.

Run:  python main.py          the HTTP API on http://localhost:5080
      python main.py --demo   the requirement examples (in memory)
      python main.py --race   two guests book the same room at the same moment (in memory)

HOTEL_SLOW_STEP makes every booking wait that many seconds between checking and saving, so the
race in tools/race_http.py happens on every run. Only on your own laptop.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from contextlib import contextmanager
from datetime import date

import uvicorn
from redis import Redis
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError, OperationalError, TimeoutError as PoolTimeout
from sqlalchemy.orm import Session

from hotel_booking.api import CountingReservationStore, NotBooked, ReplicaUnavailable, Stats, create_app
from hotel_booking.api_commit import (
    Outcome, PostgresDecisionLog, PostgresParticipant, SetupMissing, TwoPhaseCommit, check_setup,
    has_decisions_table, prepared_slots, settle,
)
from hotel_booking.api_cache import AvailabilityCache, RedisKeyValueStore
from hotel_booking.reservations import BookingResult, BookingService, DateRange, Guest
from hotel_booking.reservations.internal import (
    InMemoryReservationStore, PostgresIdempotencyStore, PostgresReservationStore,
)
from hotel_booking.payments.internal import STARTING_BALANCES, InMemoryPaymentService, PostgresPaymentService
from hotel_booking.notifications.internal import BufferedNotificationSender, EmailNotificationSender, QueuedNotificationSender
from hotel_booking.rooms import Room
from hotel_booking.rooms.internal import InMemoryRoomCatalog, PostgresRoomCatalog

R7 = Room("R7", "Standard")
R8 = Room("R8", "Deluxe")
CATALOG = InMemoryRoomCatalog([R7, R8])
MAYA = Guest("Maya", "maya@example.com")
OMAR = Guest("Omar", "omar@example.com")
NORA = Guest("Nora", "nora@example.com")


def nov(check_in: int, check_out: int) -> DateRange:
    return DateRange(date(2026, 11, check_in), date(2026, 11, check_out))


def free_rooms_line(service: BookingService, stay: DateRange) -> str:
    return f"Free rooms {stay}: " + ", ".join(r.number for r in service.find_free_rooms(stay))


def demo() -> None:
    store = InMemoryReservationStore()
    email = EmailNotificationSender()
    service = BookingService(CATALOG.all(), store, InMemoryPaymentService(STARTING_BALANCES), email)
    print(free_rooms_line(service, nov(12, 14)))
    print(f"Maya books R7 {nov(12, 14)}: {service.reserve(MAYA, R7, nov(12, 14))}")
    print(f"Omar books R7 {nov(13, 15)}: {service.reserve(OMAR, R7, nov(13, 15))}")
    print(f"Nora books R7 {nov(14, 16)}: {service.reserve(NORA, R7, nov(14, 16))}")
    print(f"Omar books R8 {nov(15, 15)}: {service.reserve(OMAR, R8, nov(15, 15))}")
    print(free_rooms_line(service, nov(12, 14)))
    print(f"Maya cancels R101: {service.cancel('R101')}")
    print(free_rooms_line(service, nov(12, 14)))
    print(f"Confirmation emails sent: {email.sent}")


def race() -> None:
    store = InMemoryReservationStore()
    service = BookingService(CATALOG.all(), store, InMemoryPaymentService(STARTING_BALANCES),
                             EmailNotificationSender(), slow_step_seconds=0.5)
    stay = nov(12, 14)
    results: dict[str, BookingResult] = {}

    def book(guest: Guest) -> None:
        results[guest.name] = service.reserve(guest, R7, stay)

    print(f"Maya and Omar both book R7 for {stay} at the same moment...")
    maya = threading.Thread(target=book, args=(MAYA,))
    omar = threading.Thread(target=book, args=(OMAR,))
    maya.start()
    time.sleep(0.1)
    omar.start()
    maya.join()
    omar.join()
    print(f"Maya: {results['Maya']}")
    print(f"Omar: {results['Omar']}")
    confirmed = store.confirmed_for(R7, stay)
    print(f"Confirmed reservations for R7 on {stay}: {confirmed}")
    if confirmed > 1:
        print("Double booking! Both requests checked before either one saved.")
    else:
        print("Only one guest has R7.")


def run_api() -> None:
    # The wiring for the web app: PostgreSQL and Redis from docker-compose.yml. HOTEL_DB_PORT and
    # HOTEL_REDIS_PORT are set when 5432 or 6379 is taken (on this laptop: 15432 and 16379).
    engine = create_engine(f"postgresql+psycopg://hotel:hotel@localhost:{os.getenv('HOTEL_DB_PORT', '5432')}/hotel")
    replica_port = os.getenv("HOTEL_REPLICA_PORT", "5433")
    replica_engine = create_engine(
        f"postgresql+psycopg://hotel:hotel@localhost:{replica_port}/hotel",
        pool_pre_ping=True, pool_timeout=2,
        connect_args={"connect_timeout": 2,
                      "options": "-c statement_timeout=1500 -c default_transaction_read_only=on"},
    )
    # P12b: the payments database, a second PostgreSQL that commits on its own. A stopped one must
    # answer at once, so a booking is refused in two seconds rather than hanging. pool_pre_ping checks a
    # pooled connection before using it, so a payments database that was stopped and started again is
    # simply connected to afresh. 127.0.0.1, not localhost: the ports are bound to 127.0.0.1, and a
    # localhost that tries ::1 first would spend the whole 2 seconds before it connected.
    payments_url = f"postgresql+psycopg://hotel:hotel@127.0.0.1:{os.getenv('HOTEL_PAYMENTS_PORT', '5434')}/payments"
    payments_engine = create_engine(payments_url, pool_pre_ping=True, connect_args={"connect_timeout": 2})
    # The coordinator's own small pools, one per database. COMMIT PREPARED and the decision never wait
    # for a connection a request is holding, and nothing connects until it is needed.
    hotel_commits = create_engine(engine.url.set(host="127.0.0.1"), pool_size=2, max_overflow=0, pool_pre_ping=True)
    payments_commits = create_engine(payments_url, pool_size=2, max_overflow=0, pool_pre_ping=True,
                                     connect_args={"connect_timeout": 2})

    def between_phases(transaction: str) -> None:
        # Step 5: the coordinator dies after the decision is written and before anybody is told.
        # os._exit stops the process at once, the way a crash does: nothing unwinds, nothing is sent.
        if os.getenv("HOTEL_CRASH_BETWEEN_PHASES") == "1":
            print(f"HOTEL_CRASH_BETWEEN_PHASES: booking-{transaction} and payment-{transaction} are prepared "
                  "and the decision is written; stopping before either database is told.", flush=True)
            os._exit(1)

    coordinator = TwoPhaseCommit(PostgresDecisionLog(hotel_commits), between_phases)
    rooms = PostgresRoomCatalog(engine).all()
    redis = Redis(host="localhost", port=int(os.getenv("HOTEL_REDIS_PORT", "6379")), decode_responses=True)
    redis.ping()  # stop here if Redis is not running
    # P12b: without the decisions table or prepared transactions, every booking with a deposit would end
    # as two stuck promises holding locks. Stop here instead and say what to run.
    try:
        check_setup(has_decisions_table(hotel_commits),
                    {"hotel": prepared_slots(hotel_commits), "payments": prepared_slots(payments_commits)})
    except SetupMissing as missing:
        sys.exit(str(missing))
    cache = AvailabilityCache(RedisKeyValueStore(redis))
    slow_step = float(os.getenv("HOTEL_SLOW_STEP", "0"))  # P09: widen the gap between check and save
    notifications = QueuedNotificationSender(
        EmailNotificationSender(send_seconds=float(os.getenv("HOTEL_EMAIL_SECONDS", "0"))),
        capacity=int(os.getenv("HOTEL_QUEUE_CAPACITY", "10")),
        workers=int(os.getenv("HOTEL_WORKERS", "1")),
    )
    stats = Stats(notifications.counts)

    @contextmanager
    def unit_of_work():
        # One request: a fresh store over its own session, counted for GET /stats; save what changed at the end.
        # P12b adds a second transaction, in the payments database, opened only when a deposit is taken -
        # so a cancel or a read never needs the payments database. If the body raises, closing both
        # sessions rolls both transactions back.
        with Session(engine) as session, Session(payments_engine) as payments_session:
            store = PostgresReservationStore(session, rooms)
            deposits = PostgresPaymentService(payments_session)
            out = BufferedNotificationSender()
            yield BookingService(rooms, CountingReservationStore(store, stats), deposits, out,
                                 slow_step_seconds=slow_step, idempotency=PostgresIdempotencyStore(session))
            # No deposit (a cancel, a retry answered from its key), or the booking was refused after the
            # deposit was taken: only the hotel database changes. Otherwise both commit, or neither does.
            if settle(coordinator, deposits.taken_for, store.saved, store.save_changes, lambda: [
                PostgresParticipant("booking", session, hotel_commits),
                PostgresParticipant("payment", payments_session, payments_commits),
            ]) == Outcome.ABORTED:
                # Before any buffered confirmation is sent.
                raise NotBooked("The two databases could not both promise to commit, so nothing was booked.")
        for message in out.messages:
            notifications.send_confirmation(message)

    @contextmanager
    def replica_reads():
        try:
            with Session(replica_engine) as session:
                store = PostgresReservationStore(session, rooms)
                yield BookingService(rooms, CountingReservationStore(store, stats), InMemoryPaymentService(STARTING_BALANCES),
                                     BufferedNotificationSender())  # reads only: it never takes a deposit
        except PoolTimeout as error:
            raise ReplicaUnavailable from error
        except DBAPIError as error:
            code = getattr(error.orig, "sqlstate", None)
            if (error.connection_invalidated or (isinstance(error, OperationalError) and code is None)
                    or code in {"40001", "57014", "57P01", "57P02", "57P03"}
                    or (code and code.startswith("08"))):
                raise ReplicaUnavailable from error
            raise

    # P09 Step 4 starts a second instance with HOTEL_PORT=5081, against the same database.
    try:
        uvicorn.run(create_app(rooms, unit_of_work, stats, cache, replica_reads=replica_reads), host="localhost",
                    port=int(os.getenv("HOTEL_PORT", "5080")))
    finally:
        notifications.close()
        replica_engine.dispose()
        payments_commits.dispose()
        hotel_commits.dispose()
        payments_engine.dispose()
        engine.dispose()
        print("Confirmation queue drained:", notifications.counts())


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--race" in sys.argv:
        race()
    else:
        run_api()

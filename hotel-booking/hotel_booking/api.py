"""The HTTP API: three endpoints that turn HTTP requests into BookingService calls and back,
GET /stats with what the searches cost, and the cache for the search.

It lives outside the four modules and uses only their public contracts. main.py decides
which store the endpoints use, through unit_of_work.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from contextlib import AbstractContextManager
from datetime import date
from pathlib import Path
from typing import Any, Callable, TypeVar

from fastapi import Body, FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response

from hotel_booking.api_cache import AvailabilityCache
from hotel_booking.reservations import (
    BookingResult, BookingService, DateRange, Guest, IdempotencyKeyReused, Reservation, ReservationStore,
)
from hotel_booking.rooms import Room

# One request's work: "with unit_of_work() as service:" gives the endpoint a BookingService,
# and whatever changed is saved when the with-block ends.
UnitOfWork = Callable[[], AbstractContextManager[BookingService]]
ReadResult = TypeVar("ReadResult")

CONTRACT = Path(__file__).resolve().parent.parent / "docs" / "openapi.yaml"
FIELDS = ("guestName", "guestEmail", "room", "checkIn", "checkOut")
BODY_DETAIL = "The body must be JSON with guestName, guestEmail, room, checkIn and checkOut."
DATE_DETAIL = "checkIn and checkOut must be dates such as 2026-11-12."
WRITE_COOKIE = "hotel-wrote-at"
PRIMARY_READ_SECONDS = 5


class NotBooked(Exception):
    """The booking could not be committed in both databases, so nothing was booked."""


class ReplicaUnavailable(Exception):
    """The replica did not serve the read. It may be retried on the primary."""


class Stats:
    """Thread-safe search counters and a snapshot from the notification worker."""

    def __init__(self, notification_counts: Callable[[], dict[str, int]] | None = None) -> None:
        self._lock = threading.Lock()
        self._counts = {"searches": 0, "databaseQueries": 0, "cacheHits": 0, "cacheMisses": 0}
        self._notification_counts = notification_counts

    def add(self, name: str) -> None:
        with self._lock:
            self._counts[name] += 1

    def as_dict(self) -> dict[str, int]:
        with self._lock:
            counts = dict(self._counts)
        notifications = (self._notification_counts() if self._notification_counts else
                         {"notificationsAccepted": 0, "notificationsRejected": 0,
                          "notificationsCompleted": 0, "notificationsQueued": 0})
        return counts | notifications


class CountingReservationStore:
    """Passes every call on to the real store and counts it: each call is one question to the database.
    It keeps the same promise as the store inside it (the decorator idea from P04)."""

    def __init__(self, store: ReservationStore, stats: Stats) -> None:
        self._store = store
        self._stats = stats

    def has_overlap(self, room: Room, stay: DateRange) -> bool:
        self._stats.add("databaseQueries")
        return self._store.has_overlap(room, stay)

    def next_reservation_id(self) -> str:
        self._stats.add("databaseQueries")  # the PostgreSQL store counts the rows: SELECT count(*)
        return self._store.next_reservation_id()

    def save(self, reservation: Reservation) -> None:
        self._stats.add("databaseQueries")
        self._store.save(reservation)

    def find(self, reservation_id: str) -> Reservation | None:
        self._stats.add("databaseQueries")
        return self._store.find(reservation_id)


def problem(status: int, title: str, detail: str) -> JSONResponse:
    """Problem details (RFC 9457): every error has the same three keys."""
    return JSONResponse({"title": title, "status": status, "detail": detail}, status,
                        media_type="application/problem+json")


def parse_date(text: Any) -> date | None:
    """A date written exactly like 2026-11-12, otherwise None."""
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def to_http(result: BookingResult) -> JSONResponse:
    """Turns a booking answer into an HTTP status code and a JSON body (L04)."""
    if result.outcome == "Accepted":
        return JSONResponse({"id": result.reservation_id, "status": "Confirmed",
                             "notificationFailed": result.notification_failed}, 201)
    if result.outcome == "Unavailable":
        return problem(409, "Unavailable", "The room is booked for at least one night of this stay.")
    if result.outcome == "DepositDeclined":
        return problem(402, "DepositDeclined", "The deposit for this stay could not be taken.")
    if result.outcome == "PaymentsUnavailable":
        return problem(503, "NotBooked", "The payments database did not answer, so nothing was booked.")
    return problem(400, "InvalidDates", "checkOut must be after checkIn.")


def create_app(rooms: list[Room], unit_of_work: UnitOfWork, stats: Stats, cache: AvailabilityCache,
               *, replica_reads: UnitOfWork | None = None, clock: Callable[[], float] = time.time) -> FastAPI:
    # docs/openapi.yaml is the contract, so FastAPI must not publish one of its own.
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    def read(request: Request, query: Callable[[BookingService], ReadResult]) -> tuple[ReadResult, str]:
        stamp = request.cookies.get(WRITE_COOKIE, "")
        recent = bool(re.fullmatch(r"[0-9]{1,16}", stamp)) and 0 <= (
            int(clock() * 1000) - int(stamp)
        ) < PRIMARY_READ_SECONDS * 1000
        if replica_reads is not None and not recent:
            try:
                with replica_reads() as service:
                    return query(service), "replica"
            except ReplicaUnavailable:
                pass
        with unit_of_work() as service:
            return query(service), "primary"

    def mark_write(request: Request, response: Response) -> None:
        response.set_cookie(WRITE_COOKIE, str(int(clock() * 1000)), max_age=PRIMARY_READ_SECONDS,
                            httponly=True, samesite="lax", secure=request.url.scheme == "https")

    @app.exception_handler(RequestValidationError)
    def not_json(request, error) -> JSONResponse:
        return problem(400, "InvalidRequest", BODY_DETAIL)

    @app.get("/openapi.yaml")
    def contract() -> Response:
        return Response(CONTRACT.read_text(encoding="utf-8"), media_type="application/yaml")

    @app.get("/stats")
    def read_stats() -> JSONResponse:
        return JSONResponse(stats.as_dict())

    @app.get("/rooms/availability")
    def find_free_rooms(request: Request, checkIn: str = "", checkOut: str = "",
                        limit: str = "20", after: str = "") -> JSONResponse:
        check_in, check_out = parse_date(checkIn), parse_date(checkOut)
        if check_in is None or check_out is None:
            return problem(400, "InvalidDates", DATE_DETAIL)
        stay = DateRange(check_in, check_out)
        if not stay.is_valid():
            return problem(400, "InvalidDates", "checkOut must be after checkIn.")
        if not re.fullmatch(r"[0-9]{1,3}", limit) or not 1 <= int(limit) <= 100:
            return problem(400, "InvalidRequest", "limit must be a whole number from 1 to 100.")

        stats.add("searches")
        # Cache-aside (L04): Redis first; only on a miss ask PostgreSQL, then keep a copy.
        key = cache.key(checkIn, checkOut)
        cached = cache.get(key)
        headers = {}
        if cached is not None:
            stats.add("cacheHits")
            numbers = cached.split(",")
            free = [room for room in rooms if room.number in numbers]
        else:
            stats.add("cacheMisses")
            free, source = read(request, lambda service: service.find_free_rooms(stay))
            headers["Hotel-Read-From"] = source
            cache.set(key, ",".join(sorted(room.number for room in free)))
        # Cursor pagination (L04): the rooms after the last one the client has seen, in text order.
        rest = sorted((room for room in free if room.number > after), key=lambda room: room.number)
        page = rest[:int(limit)]
        return JSONResponse({
            "checkIn": checkIn, "checkOut": checkOut,
            "rooms": [{"number": room.number, "type": room.type} for room in page],
            "next": page[-1].number if len(rest) > len(page) else None,
        }, headers=headers)

    @app.post("/reservations")
    def reserve(request: Request, body: Any = Body(None),
                keys: list[str] | None = Header(None, alias="Idempotency-Key")) -> JSONResponse:
        if not isinstance(body, dict) or not all(isinstance(body.get(f), str) and body[f] for f in FIELDS):
            return problem(400, "InvalidRequest", BODY_DETAIL)
        if keys is not None and (len(keys) != 1 or not re.fullmatch(r"[A-Za-z0-9._~-]{1,128}", keys[0])):
            return problem(400, "InvalidRequest", "Send one Idempotency-Key with 1 to 128 URL-safe characters.")
        check_in, check_out = parse_date(body["checkIn"]), parse_date(body["checkOut"])
        if check_in is None or check_out is None:
            return problem(400, "InvalidDates", DATE_DETAIL)
        room = next((room for room in rooms if room.number == body["room"]), None)
        if room is None:
            return problem(400, "UnknownRoom", f"There is no room {body['room']}.")

        guest = Guest(body["guestName"], body["guestEmail"])
        stay = DateRange(check_in, check_out)
        replay = False
        try:
            with unit_of_work() as service:
                if keys is None:
                    result = service.reserve(guest, room, stay)
                else:
                    payload = json.dumps([body[field] for field in FIELDS], separators=(",", ":"))
                    request_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
                    result, replay = service.reserve_with_key(guest, room, stay, keys[0], request_hash)
        except IdempotencyKeyReused:
            return problem(422, "IdempotencyKeyReused", "This key was used for a different request.")
        except NotBooked as error:
            return problem(503, "NotBooked", str(error))
        if result.outcome == "Accepted" and not replay:
            cache.invalidate()  # after the unit of work: the booking is saved in PostgreSQL
        response = to_http(result)
        if result.outcome == "Accepted":
            mark_write(request, response)
        return response

    @app.get("/reservations/{reservation_id}")
    def find_reservation(request: Request, reservation_id: str) -> JSONResponse:
        reservation, source = read(request, lambda service: service.find(reservation_id))
        if reservation is None:
            response = problem(404, "NotFound", f"There is no reservation {reservation_id}.")
        else:
            response = JSONResponse({"id": reservation.id, "room": reservation.room.number,
                                     "checkIn": reservation.stay.check_in.isoformat(),
                                     "checkOut": reservation.stay.check_out.isoformat(),
                                     "status": reservation.status.value})
        response.headers["Hotel-Read-From"] = source
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.delete("/reservations/{reservation_id}")
    def cancel(request: Request, reservation_id: str) -> Response:
        with unit_of_work() as service:
            cancelled = service.cancel(reservation_id)
        if not cancelled:
            return problem(404, "NotFound", f"There is no confirmed reservation {reservation_id}.")
        cache.invalidate()  # after the unit of work: the cancel is saved in PostgreSQL
        response = Response(status_code=204)
        mark_write(request, response)
        return response

    return app

"""Reservations' internal code: the list store and the PostgreSQL store. Only main.py and the tests create them."""
from __future__ import annotations

import threading
from datetime import date

from sqlalchemy import exists, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from hotel_booking.rooms import Room
from hotel_booking.reservations.booking import OverlapRejected
from hotel_booking.reservations.domain import DateRange, Guest, Reservation

NEXT_RESERVATION_NUMBER = text("SELECT nextval('reservation_ids')")
# The exclusion constraint in db/init.sql and the SQLSTATE PostgreSQL gives when it refuses a row.
# Only this pair means "the room is taken"; any other IntegrityError (a duplicate id is 23505) is a real fault.
NO_OVERLAP_CONSTRAINT = "reservations_no_overlap"
EXCLUSION_VIOLATION = "23P01"


class InMemoryReservationStore:
    """Keeps reservations in a list. PostgresReservationStore below keeps the same promise."""

    def __init__(self) -> None:
        self._reservations: list[Reservation] = []
        self._next_number = 101
        # One lock for the number and for check-and-append: no other thread can fit in between.
        self._lock = threading.Lock()

    def count(self) -> int:
        return len(self._reservations)

    def has_overlap(self, room: Room, stay: DateRange) -> bool:
        return any(r.blocks(room, stay) for r in self._reservations)

    def next_reservation_id(self) -> str:
        with self._lock:
            reservation_id = f"R{self._next_number}"
            self._next_number += 1
            return reservation_id

    def save(self, reservation: Reservation) -> None:
        with self._lock:  # this list is the whole database here, so the lock is its constraint
            if self.has_overlap(reservation.room, reservation.stay):
                raise OverlapRejected(f"{reservation.room.number} already has a confirmed reservation for these nights.")
            self._reservations.append(reservation)

    def find(self, reservation_id: str) -> Reservation | None:
        return next((r for r in self._reservations if r.id == reservation_id), None)

    def confirmed_for(self, room: Room, stay: DateRange) -> int:
        return sum(1 for r in self._reservations if r.blocks(room, stay))


class ReservationsTables(DeclarativeBase):
    """The tables the Reservations module owns."""


class ReservationRow(ReservationsTables):
    """One row of the reservations table in db/init.sql."""

    __tablename__ = "reservations"
    id: Mapped[str] = mapped_column(primary_key=True)
    guest_name: Mapped[str]
    guest_email: Mapped[str]
    room: Mapped[str]
    check_in: Mapped[date]
    check_out: Mapped[date]
    status: Mapped[str]


class PostgresReservationStore:
    """Keeps reservations in PostgreSQL. main.py creates one per request (a unit of work): it remembers
    the reservations it hands out, and save_changes writes their changes and commits."""

    def __init__(self, session: Session, rooms: list[Room]) -> None:
        self._session = session
        self._rooms = {room.number: room for room in rooms}
        self._loaded: list[tuple[ReservationRow, Reservation]] = []

    def count(self) -> int:
        return self._session.scalar(select(func.count()).select_from(ReservationRow))

    def next_reservation_id(self) -> str:
        # The sequence in db/init.sql: nextval never hands the same number to two requests, and it
        # neither waits for nor rolls back with the transaction that asked.
        return f"R{self._session.scalar(NEXT_RESERVATION_NUMBER)}"

    def has_overlap(self, room: Room, stay: DateRange) -> bool:
        return self._session.scalar(select(exists(self._confirmed(room, stay))))

    def save(self, reservation: Reservation) -> None:
        row = ReservationRow(
            id=reservation.id, guest_name=reservation.guest.name, guest_email=reservation.guest.email,
            room=reservation.room.number, check_in=reservation.stay.check_in,
            check_out=reservation.stay.check_out, status=reservation.status.value)
        try:
            # A savepoint, so a refused INSERT undoes only itself and the request can still commit.
            with self._session.begin_nested():
                self._session.add(row)
                self._session.flush()  # INSERT now: the constraint answers here, not at commit
        except IntegrityError as error:
            if (getattr(error.orig, "sqlstate", None) == EXCLUSION_VIOLATION
                    and error.orig.diag.constraint_name == NO_OVERLAP_CONSTRAINT):
                raise OverlapRejected(
                    f"{reservation.room.number} already has a confirmed reservation for these nights.") from error
            raise

    def find(self, reservation_id: str) -> Reservation | None:
        row = self._session.get(ReservationRow, reservation_id)
        if row is None:
            return None
        reservation = Reservation(row.id, Guest(row.guest_name, row.guest_email), self._rooms[row.room],
                                  DateRange(row.check_in, row.check_out))
        if row.status == "Cancelled":
            reservation.cancel()
        self._loaded.append((row, reservation))
        return reservation

    def confirmed_for(self, room: Room, stay: DateRange) -> int:
        return self._session.scalar(select(func.count()).select_from(self._confirmed(room, stay).subquery()))

    def save_changes(self) -> None:
        """The end of the request: copy each loaded reservation's status to its row; SQLAlchemy writes what changed."""
        for row, reservation in self._loaded:
            row.status = reservation.status.value
        self._session.commit()

    @staticmethod
    def _confirmed(room: Room, stay: DateRange):
        # Confirmed reservations of this room that share at least one night with the stay (half-open).
        return select(ReservationRow.id).where(
            ReservationRow.room == room.number, ReservationRow.status == "Confirmed",
            ReservationRow.check_in < stay.check_out, stay.check_in < ReservationRow.check_out)

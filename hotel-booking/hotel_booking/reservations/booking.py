"""BookingService and the store promise. Uses only the public contracts of Rooms and Notifications."""
from __future__ import annotations

import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from hotel_booking.notifications import Confirmation, NotificationSender
from hotel_booking.payments import PaymentService, PaymentStatus
from hotel_booking.rooms import Room
from hotel_booking.reservations.domain import DateRange, Guest, Reservation


# P12b: what a booking takes from the guest's account, per night, in euros. The deposit is not given
# back when a guest cancels: that is the hotel's rule (docs/adr-007-two-phase-commit.md).
DEPOSIT_PER_NIGHT = Decimal(120)


class OverlapRejected(Exception):
    """The store refused a save that would give a room two Confirmed reservations sharing a night.

    Every store keeps this promise in its own way: the list store checks under its lock, PostgreSQL with
    the exclusion constraint reservations_no_overlap. BookingService answers Unavailable, as the pre-check does.
    """


class ReservationStore(Protocol):
    """Interface: what BookingService needs from wherever reservations are kept."""

    def has_overlap(self, room: Room, stay: DateRange) -> bool: ...

    def next_reservation_id(self) -> str:
        """The id for the next reservation. Only the store can hand out an id no other request also gets:
        counting the rows cannot, because two requests that count before either has saved both get R101."""
        ...

    def save(self, reservation: Reservation) -> None:
        """Writes the reservation. Raises OverlapRejected instead if the room already has a Confirmed
        reservation sharing a night: the pre-check in reserve() can be overtaken, this cannot."""
        ...

    def find(self, reservation_id: str) -> Reservation | None: ...


@dataclass(frozen=True)
class BookingResult:
    outcome: str  # "Accepted", "Unavailable", "InvalidDates", "DepositDeclined" or "PaymentsUnavailable"
    reservation_id: str | None = None
    notification_failed: bool = False  # R6: saved and Accepted, but the confirmation was not sent

    def __str__(self) -> str:
        return f"{self.outcome} {self.reservation_id}" if self.reservation_id else self.outcome


class IdempotencyKeyReused(Exception):
    """The key already belongs to a different booking request."""


@dataclass(frozen=True)
class StoredBooking:
    request_hash: str
    result: BookingResult


class IdempotencyStore(Protocol):
    """Claims and reservations share the same transaction."""

    def claim(self, key: str, request_hash: str) -> StoredBooking | None: ...
    def complete(self, key: str, result: BookingResult) -> None: ...
    def release(self, key: str) -> None: ...


class BookingService:
    def __init__(
        self,
        rooms: list[Room],
        store: ReservationStore,
        payments: PaymentService,
        notifications: NotificationSender,
        slow_step_seconds: float = 0,
        idempotency: IdempotencyStore | None = None,
    ) -> None:
        self.rooms = rooms
        self.store = store
        self.payments = payments
        self.notifications = notifications
        self.slow_step_seconds = slow_step_seconds  # 0 normally; the race demo makes this step slow
        self._idempotency = idempotency

    def find_free_rooms(self, stay: DateRange) -> list[Room]:
        return [room for room in self.rooms if not self.store.has_overlap(room, stay)]

    def reserve(self, guest: Guest, room: Room, stay: DateRange) -> BookingResult:
        if not stay.is_valid():
            return BookingResult("InvalidDates")
        if self.store.has_overlap(room, stay):
            return BookingResult("Unavailable")
        time.sleep(self.slow_step_seconds)
        reservation = Reservation(self.store.next_reservation_id(), guest, room, stay)
        # P12b: the deposit comes before the save, so a guest who cannot pay leaves nothing behind -
        # in a list in memory as well as in PostgreSQL. In PostgreSQL the two writes are in two
        # databases, and the unit of work in main.py commits them both or neither.
        paid = self.payments.take_deposit(reservation.id, guest.email, DEPOSIT_PER_NIGHT * stay.nights())
        if paid == PaymentStatus.DECLINED:
            return BookingResult("DepositDeclined")
        if paid == PaymentStatus.UNAVAILABLE:
            return BookingResult("PaymentsUnavailable")
        try:
            self.store.save(reservation)
        except OverlapRejected:
            # Another booking saved an overlapping stay after our check and before our save.
            return BookingResult("Unavailable")
        try:
            # Notifications gets its own message: the five fields it needs, not the Reservation.
            self.notifications.send_confirmation(
                Confirmation(reservation.id, guest.email, room.number, stay.check_in, stay.check_out)
            )
        except Exception:  # R6: a failed message must not undo or hide a saved booking
            return BookingResult("Accepted", reservation.id, notification_failed=True)
        return BookingResult("Accepted", reservation.id)

    def reserve_with_key(self, guest: Guest, room: Room, stay: DateRange, key: str,
                         request_hash: str) -> tuple[BookingResult, bool]:
        if self._idempotency is None:
            raise RuntimeError("This booking service has no idempotency store.")
        previous = self._idempotency.claim(key, request_hash)
        if previous is not None:
            if previous.request_hash != request_hash:
                raise IdempotencyKeyReused
            return previous.result, True

        result = self.reserve(guest, room, stay)
        if result.outcome == "Accepted":
            self._idempotency.complete(key, result)
        else:
            self._idempotency.release(key)
        return result, False

    def cancel(self, reservation_id: str) -> bool:
        reservation = self.store.find(reservation_id)
        return reservation.cancel() if reservation else False

    def find(self, reservation_id: str) -> Reservation | None:
        return self.store.find(reservation_id)

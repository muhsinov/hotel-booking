"""BookingService and the store promise. Uses only the public contracts of Rooms and Notifications."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

from hotel_booking.notifications import Confirmation, NotificationSender
from hotel_booking.rooms import Room
from hotel_booking.reservations.domain import DateRange, Guest, Reservation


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
    outcome: str  # "Accepted", "Unavailable" or "InvalidDates"
    reservation_id: str | None = None
    notification_failed: bool = False  # R6: saved and Accepted, but the confirmation was not sent

    def __str__(self) -> str:
        return f"{self.outcome} {self.reservation_id}" if self.reservation_id else self.outcome


class BookingService:
    def __init__(
        self,
        rooms: list[Room],
        store: ReservationStore,
        notifications: NotificationSender,
        slow_step_seconds: float = 0,
    ) -> None:
        self.rooms = rooms
        self.store = store
        self.notifications = notifications
        self.slow_step_seconds = slow_step_seconds  # 0 normally; the race demo makes this step slow

    def find_free_rooms(self, stay: DateRange) -> list[Room]:
        return [room for room in self.rooms if not self.store.has_overlap(room, stay)]

    def reserve(self, guest: Guest, room: Room, stay: DateRange) -> BookingResult:
        if not stay.is_valid():
            return BookingResult("InvalidDates")
        if self.store.has_overlap(room, stay):
            return BookingResult("Unavailable")
        time.sleep(self.slow_step_seconds)
        reservation = Reservation(self.store.next_reservation_id(), guest, room, stay)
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

    def cancel(self, reservation_id: str) -> bool:
        reservation = self.store.find(reservation_id)
        return reservation.cancel() if reservation else False

    def find(self, reservation_id: str) -> Reservation | None:
        return self.store.find(reservation_id)

"""BookingService: the booking steps. It depends only on the two promises."""
from __future__ import annotations

import time
from dataclasses import dataclass

from .domain import DateRange, Guest, Reservation, Room
from .notifications import NotificationSender
from .stores import ReservationStore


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
        reservation = Reservation(self.store.next_id(), guest, room, stay)
        self.store.save(reservation)
        try:
            self.notifications.send_confirmation(reservation)
        except Exception:  # R6: a failed message must not undo or hide a saved booking
            return BookingResult("Accepted", reservation.id, notification_failed=True)
        return BookingResult("Accepted", reservation.id)

    def cancel(self, reservation_id: str) -> bool:
        reservation = self.store.find(reservation_id)
        return reservation.cancel() if reservation else False

    def find(self, reservation_id: str) -> Reservation | None:
        return self.store.find(reservation_id)

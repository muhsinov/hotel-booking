"""The storage promise and the in-memory store that keeps it."""
from __future__ import annotations

from typing import Protocol

from .domain import DateRange, Reservation, Room


class ReservationStore(Protocol):
    """Interface: what BookingService needs from wherever reservations are kept."""

    def has_overlap(self, room: Room, stay: DateRange) -> bool: ...

    def next_id(self) -> str: ...

    def save(self, reservation: Reservation) -> None: ...

    def find(self, reservation_id: str) -> Reservation | None: ...


class InMemoryReservationStore:
    """Keeps reservations in a list. P07 adds a database store next to it."""

    def __init__(self) -> None:
        self._reservations: list[Reservation] = []
        self._next_number = 101

    def count(self) -> int:
        return len(self._reservations)

    def has_overlap(self, room: Room, stay: DateRange) -> bool:
        return any(r.blocks(room, stay) for r in self._reservations)

    def next_id(self) -> str:
        reservation_id = f"R{self._next_number}"
        self._next_number += 1
        return reservation_id

    def save(self, reservation: Reservation) -> None:
        self._reservations.append(reservation)

    def find(self, reservation_id: str) -> Reservation | None:
        return next((r for r in self._reservations if r.id == reservation_id), None)

    def confirmed_for(self, room: Room, stay: DateRange) -> int:
        return sum(1 for r in self._reservations if r.blocks(room, stay))

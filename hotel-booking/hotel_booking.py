"""P03 - Hotel booking, version 1: one file, everything kept in memory.

Run:  python hotel_booking.py          the requirement examples (R1-R5)
      python hotel_booking.py --race   two guests book the same room at the same moment
"""
from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass
from datetime import date
from enum import Enum


# --- 7.1 DateRange: the stay and the overlap rule ---------------------------------------------
@dataclass(frozen=True)
class DateRange:
    """A stay: the check-in night counts, the check-out day does not (half-open range)."""

    check_in: date
    check_out: date

    def is_valid(self) -> bool:
        return self.check_out > self.check_in

    def overlaps(self, other: DateRange) -> bool:
        # Two stays share a night only if each one starts before the other one ends.
        return self.check_in < other.check_out and other.check_in < self.check_out

    def __str__(self) -> str:
        return f"{self.check_in.day}-{self.check_out.day} {self.check_in:%b}"


# --- 7.2 Guest and Room: plain data -----------------------------------------------------------
@dataclass(frozen=True)
class Guest:
    name: str
    email: str


@dataclass(frozen=True)
class Room:
    number: str
    type: str


# --- 7.3 Reservation: knows its own status ----------------------------------------------------
class ReservationStatus(Enum):
    CONFIRMED = "Confirmed"
    CANCELLED = "Cancelled"


class Reservation:
    def __init__(self, reservation_id: str, guest: Guest, room: Room, stay: DateRange) -> None:
        self.id = reservation_id
        self.guest = guest
        self.room = room  # referred to (plain line in the class diagram)
        self.stay = stay  # owned (filled diamond)
        self.status = ReservationStatus.CONFIRMED

    def blocks(self, room: Room, stay: DateRange) -> bool:
        """True if this reservation keeps `room` busy on any night of `stay`."""
        return (
            self.status is ReservationStatus.CONFIRMED
            and self.room == room
            and self.stay.overlaps(stay)
        )

    def cancel(self) -> bool:
        if self.status is ReservationStatus.CANCELLED:
            return False
        self.status = ReservationStatus.CANCELLED
        return True


# --- 7.4 ReservationStore: where reservations are kept ----------------------------------------
class ReservationStore:
    """Keeps reservations in a list in memory. A later practice replaces it with a database."""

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


# --- 7.5 EmailSender and BookingResult --------------------------------------------------------
class EmailSender:
    """Simulated: sends nothing, only counts confirmations."""

    def __init__(self) -> None:
        self.sent = 0

    def send_confirmation(self, guest: Guest, reservation_id: str) -> None:
        self.sent += 1


@dataclass(frozen=True)
class BookingResult:
    outcome: str  # "Accepted", "Unavailable" or "InvalidDates"
    reservation_id: str | None = None

    def __str__(self) -> str:
        return f"{self.outcome} {self.reservation_id}" if self.reservation_id else self.outcome


# --- 7.6 BookingService: runs each request in order --------------------------------------------
class BookingService:
    def __init__(
        self,
        rooms: list[Room],
        store: ReservationStore,
        email: EmailSender,
        slow_step_seconds: float = 0,
    ) -> None:
        self.rooms = rooms
        self.store = store  # handed in from outside ("uses", dashed arrow)
        self.email = email
        self.slow_step_seconds = slow_step_seconds

    def find_free_rooms(self, stay: DateRange) -> list[Room]:
        return [room for room in self.rooms if not self.store.has_overlap(room, stay)]

    def reserve(self, guest: Guest, room: Room, stay: DateRange) -> BookingResult:
        if not stay.is_valid():  # diamond 1
            return BookingResult("InvalidDates")
        if self.store.has_overlap(room, stay):  # diamond 2: check ...
            return BookingResult("Unavailable")
        time.sleep(self.slow_step_seconds)  # ... the gap (0 in the normal demo) ...
        reservation = Reservation(self.store.next_id(), guest, room, stay)
        self.store.save(reservation)  # ... then act
        self.email.send_confirmation(guest, reservation.id)
        return BookingResult("Accepted", reservation.id)

    def cancel(self, reservation_id: str) -> bool:
        reservation = self.store.find(reservation_id)
        return reservation.cancel() if reservation else False

    def find(self, reservation_id: str) -> Reservation | None:
        return self.store.find(reservation_id)


# --- 7.7 The demo: Maya, Omar and Nora ----------------------------------------------------------
R7 = Room("R7", "Standard")
R8 = Room("R8", "Deluxe")
MAYA = Guest("Maya", "maya@example.com")
OMAR = Guest("Omar", "omar@example.com")
NORA = Guest("Nora", "nora@example.com")


def nov(check_in: int, check_out: int) -> DateRange:
    return DateRange(date(2026, 11, check_in), date(2026, 11, check_out))


def free_rooms_line(service: BookingService, stay: DateRange) -> str:
    return f"Free rooms {stay}: " + ", ".join(r.number for r in service.find_free_rooms(stay))


def demo() -> None:
    email = EmailSender()
    service = BookingService([R7, R8], ReservationStore(), email)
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
    store = ReservationStore()
    service = BookingService([R7, R8], store, EmailSender(), slow_step_seconds=0.5)
    stay = nov(12, 14)
    results: dict[str, BookingResult] = {}

    def book(guest: Guest) -> None:
        results[guest.name] = service.reserve(guest, R7, stay)

    print(f"Maya and Omar both book R7 for {stay} at the same moment...")
    maya = threading.Thread(target=book, args=(MAYA,))
    omar = threading.Thread(target=book, args=(OMAR,))
    maya.start()
    time.sleep(0.1)  # Omar clicks a tenth of a second later
    omar.start()
    maya.join()
    omar.join()
    print(f"Maya: {results['Maya']}")
    print(f"Omar: {results['Omar']}")
    confirmed = store.confirmed_for(R7, stay)
    print(f"Confirmed reservations for R7 on {stay}: {confirmed}")
    if confirmed > 1:
        print("Double booking! Both requests checked before either one saved.")


if __name__ == "__main__":
    race() if "--race" in sys.argv else demo()

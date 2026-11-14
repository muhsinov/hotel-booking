"""P06 - Hotel booking as a modular monolith: the same app as P04, sorted into four modules.

This file is the wiring (composition root): the only app file that names internal classes.
It picks the room catalog, the store and the sender and passes them into BookingService.

Run:  python main.py          the requirement examples
      python main.py --race   two guests book the same room at the same moment
"""
from __future__ import annotations

import sys
import threading
import time
from datetime import date

from hotel_booking.reservations import BookingResult, BookingService, DateRange, Guest
from hotel_booking.reservations.internal import InMemoryReservationStore
from hotel_booking.notifications.internal import EmailNotificationSender
from hotel_booking.rooms import Room
from hotel_booking.rooms.internal import InMemoryRoomCatalog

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
    service = BookingService(CATALOG.all(), store, email)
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
    service = BookingService(CATALOG.all(), store, EmailNotificationSender(), slow_step_seconds=0.5)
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


if __name__ == "__main__":
    race() if "--race" in sys.argv else demo()

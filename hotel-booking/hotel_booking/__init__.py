"""Hotel booking app (P04 structure: one job per module)."""
from .booking import BookingResult, BookingService
from .domain import DateRange, Guest, Reservation, ReservationStatus, Room
from .notifications import EmailNotificationSender, NotificationSender, SmsNotificationSender
from .stores import InMemoryReservationStore, ReservationStore

__all__ = [
    "BookingResult",
    "BookingService",
    "DateRange",
    "EmailNotificationSender",
    "Guest",
    "InMemoryReservationStore",
    "NotificationSender",
    "Reservation",
    "ReservationStatus",
    "ReservationStore",
    "Room",
    "SmsNotificationSender",
]

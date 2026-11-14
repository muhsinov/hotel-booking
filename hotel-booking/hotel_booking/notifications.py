"""The notification promise and the senders that keep it."""
from __future__ import annotations

from typing import Protocol

from .domain import Reservation


class NotificationSender(Protocol):
    """Interface: whoever BookingService is given can send one confirmation."""

    def send_confirmation(self, reservation: Reservation) -> None: ...


class EmailNotificationSender:
    """Simulated email: sends nothing, only counts confirmations."""

    def __init__(self) -> None:
        self.sent = 0

    def send_confirmation(self, reservation: Reservation) -> None:
        self.sent += 1


class SmsNotificationSender:
    """Simulated SMS: keeps the same promise, so BookingService needs no change (O in SOLID)."""

    def __init__(self) -> None:
        self.sent = 0

    def send_confirmation(self, reservation: Reservation) -> None:
        self.sent += 1

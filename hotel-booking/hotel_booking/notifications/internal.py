"""Notifications' internal senders: only main.py and the tests create them."""
from __future__ import annotations

from hotel_booking.notifications import Confirmation


class EmailNotificationSender:
    """Simulated email: sends nothing, only counts confirmations."""

    def __init__(self) -> None:
        self.sent = 0

    def send_confirmation(self, confirmation: Confirmation) -> None:
        self.sent += 1


class SmsNotificationSender:
    """Simulated SMS: keeps the same promise as the email sender."""

    def __init__(self) -> None:
        self.sent = 0

    def send_confirmation(self, confirmation: Confirmation) -> None:
        self.sent += 1

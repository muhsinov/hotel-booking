"""Notifications: telling guests what happened. Public contract: Confirmation and NotificationSender."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol


@dataclass(frozen=True)
class Confirmation:
    """Notifications' own message: the five fields from "Between contexts", not the Reservation class."""

    reservation_id: str
    guest_email: str
    room_number: str
    check_in: date
    check_out: date


class NotificationSender(Protocol):
    """Give me a Confirmation and I will tell the guest (or raise if the message cannot be sent)."""

    def send_confirmation(self, confirmation: Confirmation) -> None: ...


__all__ = ["Confirmation", "NotificationSender"]

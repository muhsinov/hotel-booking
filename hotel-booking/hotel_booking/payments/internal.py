"""Payments' internal code: only main.py and the tests create it."""
from __future__ import annotations

import threading
from decimal import Decimal

from hotel_booking.payments import PaymentStatus

# P12b: the guests' accounts, as db/payments.sql creates them in the payments database.
STARTING_BALANCES = {
    "maya@example.com": Decimal(500),
    "omar@example.com": Decimal(500),
    "nora@example.com": Decimal(500),
    "ali@example.com": Decimal(100),
    "guest@example.com": Decimal(100000),  # tools/burst.py books 30 nights as this guest
}


class InMemoryPaymentService:
    """The payments database in a dictionary, for the demo, the race and the tests.

    It has no transactions, like InMemoryReservationStore: a deposit taken for a booking that the
    store then refuses stays taken here. In PostgreSQL the unit of work rolls the two back together.
    """

    def __init__(self, balances: dict[str, Decimal]) -> None:
        self.balances = dict(balances)
        self.taken: dict[str, Decimal] = {}  # reservation id -> the deposit taken for it
        self._lock = threading.Lock()

    def take_deposit(self, reservation_id: str, guest_email: str, amount: Decimal) -> PaymentStatus:
        with self._lock:
            balance = self.balances.get(guest_email)
            if balance is None or balance < amount:
                return PaymentStatus.DECLINED
            self.balances[guest_email] = balance - amount
            self.taken[reservation_id] = amount
            return PaymentStatus.PAID

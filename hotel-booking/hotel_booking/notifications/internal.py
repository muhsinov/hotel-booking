"""Notifications' internal senders: only main.py and the tests create them."""
from __future__ import annotations

import logging
import math
import time
from collections import deque
from threading import Condition, Lock, Thread

from hotel_booking.notifications import Confirmation, NotificationSender


logger = logging.getLogger(__name__)


class EmailNotificationSender:
    """Simulated email: sends nothing, only counts confirmations."""

    def __init__(self, send_seconds: float = 0) -> None:
        if not math.isfinite(send_seconds) or send_seconds < 0:
            raise ValueError("Email delay must be finite and non-negative.")
        self.sent = 0
        self.send_seconds = send_seconds
        self._lock = Lock()

    def send_confirmation(self, confirmation: Confirmation) -> None:
        if self.send_seconds:
            time.sleep(self.send_seconds)
        with self._lock:
            self.sent += 1


class SmsNotificationSender:
    """Simulated SMS: keeps the same promise as the email sender."""

    def __init__(self) -> None:
        self.sent = 0

    def send_confirmation(self, confirmation: Confirmation) -> None:
        self.sent += 1


class BufferedNotificationSender:
    """Holds this transaction's confirmations until the caller commits."""

    def __init__(self) -> None:
        self.messages: list[Confirmation] = []

    def send_confirmation(self, confirmation: Confirmation) -> None:
        self.messages.append(confirmation)


class QueuedNotificationSender:
    """A bounded, process-local queue for best-effort confirmation delivery."""

    def __init__(self, sender: NotificationSender, capacity: int, workers: int = 1) -> None:
        if capacity < 1 or workers < 1:
            raise ValueError("Notification capacity and workers must be positive.")
        self._sender = sender
        self._capacity = capacity
        self._pending: deque[Confirmation] = deque()
        self._ready = Condition()
        self._closed = False
        self._accepted = 0
        self._rejected = 0
        self._completed = 0
        self._workers = [
            Thread(target=self._run, name=f"hotel-email-{index + 1}", daemon=True)
            for index in range(workers)
        ]
        for worker in self._workers:
            worker.start()

    def send_confirmation(self, confirmation: Confirmation) -> None:
        with self._ready:
            if self._closed or len(self._pending) >= self._capacity:
                self._rejected += 1
                return
            self._pending.append(confirmation)
            self._accepted += 1
            self._ready.notify()

    def counts(self) -> dict[str, int]:
        with self._ready:
            return {"notificationsAccepted": self._accepted, "notificationsRejected": self._rejected,
                    "notificationsCompleted": self._completed, "notificationsQueued": len(self._pending)}

    def close(self) -> None:
        with self._ready:
            self._closed = True
            self._ready.notify_all()
        for worker in self._workers:
            worker.join()

    def _run(self) -> None:
        while True:
            with self._ready:
                self._ready.wait_for(lambda: self._pending or self._closed)
                if not self._pending:
                    return
                message = self._pending.popleft()
            try:
                self._sender.send_confirmation(message)
            except Exception:
                logger.warning("A confirmation delivery failed.")
            finally:
                with self._ready:
                    self._completed += 1

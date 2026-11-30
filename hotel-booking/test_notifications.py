import threading
import unittest
from datetime import date

from hotel_booking.notifications import Confirmation
from hotel_booking.notifications.internal import QueuedNotificationSender


def confirmation(number):
    return Confirmation(f"R{number}", "guest@example.com", "R7",
                        date(2026, 11, 12), date(2026, 11, 13))


class NotificationQueueTests(unittest.TestCase):
    def test_full_queue_refuses_without_waiting_for_the_sender(self):
        started = threading.Event()
        release = threading.Event()
        delivered = []

        class SlowSender:
            def send_confirmation(self, message):
                started.set()
                release.wait(5)
                delivered.append(message.reservation_id)

        sender = QueuedNotificationSender(SlowSender(), capacity=1, workers=1)
        try:
            sender.send_confirmation(confirmation(101))
            self.assertTrue(started.wait(2))
            sender.send_confirmation(confirmation(102))
            sender.send_confirmation(confirmation(103))
            self.assertEqual({"notificationsAccepted": 2, "notificationsRejected": 1,
                              "notificationsCompleted": 0, "notificationsQueued": 1},
                             sender.counts())
        finally:
            release.set()
            sender.close()
        self.assertEqual(["R101", "R102"], delivered)
        self.assertEqual(2, sender.counts()["notificationsCompleted"])
        self.assertEqual(0, sender.counts()["notificationsQueued"])

    def test_a_failed_delivery_does_not_stop_the_worker(self):
        delivered = []

        class FailingOnce:
            def send_confirmation(self, message):
                if message.reservation_id == "R101":
                    raise RuntimeError("simulated failure")
                delivered.append(message.reservation_id)

        sender = QueuedNotificationSender(FailingOnce(), capacity=2, workers=1)
        with self.assertLogs("hotel_booking.notifications.internal", level="WARNING"):
            sender.send_confirmation(confirmation(101))
            sender.send_confirmation(confirmation(102))
            sender.close()
        self.assertEqual(["R102"], delivered)
        self.assertEqual(2, sender.counts()["notificationsCompleted"])

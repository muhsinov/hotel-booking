import unittest
from contextlib import nullcontext
from datetime import date

from psycopg.errors import DeadlockDetected
from sqlalchemy.exc import OperationalError

from hotel_booking.reservations import DateRange, Guest, Reservation
from hotel_booking.reservations.internal import PostgresReservationStore
from hotel_booking.rooms import Room


class PostgresStoreTests(unittest.TestCase):
    def test_deadlocked_insert_gets_one_fresh_savepoint(self):
        attempts = []

        class DeadlocksOnce:
            def begin_nested(self):
                attempts.append("savepoint")
                return nullcontext()

            def add(self, row):
                self.id = row.id

            def flush(self):
                if len(attempts) == 1:
                    raise OperationalError(None, None, DeadlockDetected())

        room = Room("R7", "Standard")
        session = DeadlocksOnce()
        store = PostgresReservationStore(session, [room])
        store.save(Reservation("R101", Guest("Maya", "maya@example.com"), room,
                               DateRange(date(2026, 11, 12), date(2026, 11, 13))))
        self.assertEqual(["savepoint", "savepoint"], attempts)
        self.assertEqual("R101", session.id)

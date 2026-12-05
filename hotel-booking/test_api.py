"""The API tests: HTTP in, HTTP out, with the reservations in a list (no server, no database).
The last two (P09) are about two bookings for one room at the same moment.

Run them with the other tests from the hotel-booking folder:  python -m unittest -v
"""
import threading
import time
import unittest
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from hotel_booking.api import CountingReservationStore, NotBooked, ReplicaUnavailable, Stats, create_app
from hotel_booking.api_cache import AvailabilityCache
from hotel_booking.notifications.internal import EmailNotificationSender
from hotel_booking.payments import PaymentStatus
from hotel_booking.payments.internal import STARTING_BALANCES, InMemoryPaymentService
from hotel_booking.reservations import BookingService, DateRange, Guest, OverlapRejected, Reservation, StoredBooking
from hotel_booking.reservations.internal import InMemoryReservationStore
from hotel_booking.rooms import Room

R7 = Room("R7", "Standard")
R8 = Room("R8", "Deluxe")
SEARCH = "/rooms/availability?checkIn=2026-11-12&checkOut=2026-11-14"
MAYA = {"guestName": "Maya", "guestEmail": "maya@example.com", "room": "R7",
        "checkIn": "2026-11-12", "checkOut": "2026-11-14"}
BOTH_FREE = ('{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R7","type":"Standard"},'
             '{"number":"R8","type":"Deluxe"}],"next":null}')
ONLY_R8 = '{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R8","type":"Deluxe"}],"next":null}'
OMAR = {"guestName": "Omar", "guestEmail": "omar@example.com", "room": "R7",
        "checkIn": "2026-11-13", "checkOut": "2026-11-15"}


class InMemoryKeyValueStore:
    """Redis's three commands on a dictionary. The tests run in a second, so the 30 s TTL never ends."""

    def __init__(self) -> None:
        self._values: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self._values.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self._values[key] = value

    def increment(self, key: str) -> None:
        self._values[key] = str(int(self._values.get(key, "0")) + 1)


class TestIdempotencyStore:
    """A sequential test fixture. The PostgreSQL store owns concurrent claims."""

    def __init__(self):
        self.hashes = {}
        self.bookings = {}

    def claim(self, key, request_hash):
        if key in self.bookings:
            return self.bookings[key]
        self.hashes[key] = request_hash
        return None

    def complete(self, key, result):
        self.bookings[key] = StoredBooking(self.hashes.pop(key), result)

    def release(self, key):
        del self.hashes[key]


def new_client(store: InMemoryReservationStore | None = None, slow_step_seconds: float = 0,
               *, payments: InMemoryPaymentService | None = None, replica_reads=None, clock=time.time) -> TestClient:
    """The web app with the in-memory store and cache; FastAPI's TestClient sends the requests without a network."""
    stats = Stats()
    store = store if store is not None else InMemoryReservationStore()
    payments = payments if payments is not None else InMemoryPaymentService(STARTING_BALANCES)
    service = BookingService([R7, R8], CountingReservationStore(store, stats), payments, EmailNotificationSender(),
                             slow_step_seconds=slow_step_seconds, idempotency=TestIdempotencyStore())

    @contextmanager
    def unit_of_work():
        yield service  # a list in memory has nothing to save at the end of a request

    return TestClient(create_app([R7, R8], unit_of_work, stats, AvailabilityCache(InMemoryKeyValueStore()),
                                 replica_reads=replica_reads, clock=clock))


class ApiTests(unittest.TestCase):
    def test_search_answers_200_with_the_free_rooms(self):
        response = new_client().get(SEARCH)
        self.assertEqual(200, response.status_code)
        self.assertEqual('{"checkIn":"2026-11-12","checkOut":"2026-11-14","rooms":[{"number":"R7","type":"Standard"},'
                         '{"number":"R8","type":"Deluxe"}],"next":null}', response.text)

    def test_booking_answers_201_then_409_for_a_shared_night(self):
        client = new_client()
        first = client.post("/reservations", json=MAYA)
        self.assertEqual(201, first.status_code)
        self.assertEqual('{"id":"R101","status":"Confirmed","notificationFailed":false}', first.text)
        second = client.post("/reservations", json=OMAR)
        self.assertEqual(409, second.status_code)
        self.assertEqual("Unavailable", second.json()["title"])

    def test_same_key_replays_the_booking_without_creating_another(self):
        store = InMemoryReservationStore()
        client = new_client(store)
        headers = {"Idempotency-Key": "k-7f3a"}
        first = client.post("/reservations", json=MAYA, headers=headers)
        replay = client.post("/reservations", json=dict(reversed(list(MAYA.items()))), headers=headers)
        self.assertEqual(201, first.status_code)
        self.assertEqual(201, replay.status_code)
        self.assertEqual(first.content, replay.content)
        self.assertEqual(1, store.count())

    def test_a_key_cannot_be_used_for_a_different_room(self):
        store = InMemoryReservationStore()
        client = new_client(store)
        headers = {"Idempotency-Key": "k-7f3a"}
        self.assertEqual(201, client.post("/reservations", json=MAYA, headers=headers).status_code)
        reused = client.post("/reservations", json={**MAYA, "room": "R8"}, headers=headers)
        self.assertEqual(422, reused.status_code)
        self.assertEqual("IdempotencyKeyReused", reused.json()["title"])
        self.assertEqual(1, store.count())

    def test_distinct_keys_create_distinct_bookings(self):
        store = InMemoryReservationStore()
        client = new_client(store)
        first = client.post("/reservations", json=MAYA, headers={"Idempotency-Key": "first"})
        second = client.post("/reservations", json={**MAYA, "room": "R8"},
                             headers={"Idempotency-Key": "second"})
        self.assertEqual((201, 201), (first.status_code, second.status_code))
        self.assertNotEqual(first.json()["id"], second.json()["id"])
        self.assertEqual(2, store.count())

    def test_wrong_dates_answer_400_with_problem_details(self):
        response = new_client().post("/reservations",
                                     json={**OMAR, "room": "R8", "checkIn": "2026-11-15", "checkOut": "2026-11-15"})
        self.assertEqual(400, response.status_code)
        self.assertEqual("application/problem+json", response.headers["content-type"])
        self.assertEqual('{"title":"InvalidDates","status":400,"detail":"checkOut must be after checkIn."}',
                         response.text)

    def test_cancel_answers_204_then_404(self):
        client = new_client()
        client.post("/reservations", json=MAYA)
        self.assertEqual(204, client.delete("/reservations/R101").status_code)
        second = client.delete("/reservations/R101")
        self.assertEqual(404, second.status_code)
        self.assertEqual("NotFound", second.json()["title"])

    def test_a_just_booked_reservation_can_be_read(self):
        client = new_client()
        book = client.post("/reservations", json=MAYA)
        response = client.get(f"/reservations/{book.json()['id']}")
        self.assertEqual(200, response.status_code)
        self.assertEqual("primary", response.headers["Hotel-Read-From"])
        self.assertEqual({"id": "R101", "room": "R7", "checkIn": "2026-11-12", "checkOut": "2026-11-14",
                          "status": "Confirmed"}, response.json())

    def test_cancelling_also_sets_a_recent_write_cookie(self):
        client = new_client()
        client.post("/reservations", json=MAYA)
        response = client.delete("/reservations/R101")
        self.assertEqual(204, response.status_code)
        self.assertIn("hotel-wrote-at", response.cookies)

    def test_client_reads_primary_for_five_seconds_while_replica_is_behind(self):
        now = 100.0
        behind = InMemoryReservationStore()

        @contextmanager
        def replica_reads():
            yield BookingService([R7, R8], behind, InMemoryPaymentService(STARTING_BALANCES), EmailNotificationSender())

        writer = new_client(replica_reads=replica_reads, clock=lambda: now)
        book = writer.post("/reservations", json=MAYA)
        path = f"/reservations/{book.json()['id']}"
        self.assertIn("Max-Age=5", book.headers["set-cookie"])
        cookie = {"Cookie": f"hotel-wrote-at={book.cookies['hotel-wrote-at']}"}
        reader = TestClient(writer.app)

        now += 4.999
        fresh = reader.get(path, headers=cookie)
        alone = reader.get(path)
        self.assertEqual((200, "primary"), (fresh.status_code, fresh.headers["Hotel-Read-From"]))
        self.assertEqual((404, "replica"), (alone.status_code, alone.headers["Hotel-Read-From"]))
        self.assertEqual("private, no-store", alone.headers["Cache-Control"])

        now = 105.0
        expired = reader.get(path, headers=cookie)
        self.assertEqual((404, "replica"), (expired.status_code, expired.headers["Hotel-Read-From"]))

    def test_an_unavailable_replica_falls_back_to_primary(self):
        @contextmanager
        def replica_reads():
            raise ReplicaUnavailable
            yield

        writer = new_client(replica_reads=replica_reads)
        book = writer.post("/reservations", json=MAYA)
        reader = TestClient(writer.app)
        reservation = reader.get(f"/reservations/{book.json()['id']}")
        search = reader.get(SEARCH)
        self.assertEqual((200, "primary"), (reservation.status_code, reservation.headers["Hotel-Read-From"]))
        self.assertEqual("primary", search.headers["Hotel-Read-From"])
        self.assertNotIn("Hotel-Read-From", reader.get(SEARCH).headers)

    def test_the_second_search_is_answered_by_the_cache(self):
        client = new_client()
        first = client.get(SEARCH)
        second = client.get(SEARCH)
        self.assertEqual(first.text, second.text)
        self.assertEqual({"searches": 2, "databaseQueries": 2, "cacheHits": 1, "cacheMisses": 1,
                          "notificationsAccepted": 0, "notificationsRejected": 0,
                          "notificationsCompleted": 0, "notificationsQueued": 0},
                         client.get("/stats").json())

    def test_a_booking_and_a_cancel_make_the_next_search_fresh(self):
        client = new_client()
        self.assertEqual(BOTH_FREE, client.get(SEARCH).text)
        self.assertEqual(201, client.post("/reservations", json=MAYA).status_code)
        self.assertEqual(ONLY_R8, client.get(SEARCH).text)
        self.assertEqual(204, client.delete("/reservations/R101").status_code)
        self.assertEqual(BOTH_FREE, client.get(SEARCH).text)

    def test_two_bookings_at_the_same_moment_give_the_room_one_reservation(self):
        # The race of tools/race_http.py: both requests pass the pre-check, and only one may be saved.
        store = InMemoryReservationStore()
        client = new_client(store, slow_step_seconds=0.3)
        statuses: list[int] = []
        same_nights = {**MAYA, "guestName": "Omar", "guestEmail": "omar@example.com"}
        requests = [threading.Thread(target=lambda body=body: statuses.append(
            client.post("/reservations", json=body).status_code)) for body in (MAYA, same_nights)]
        for request in requests:
            request.start()
        for request in requests:
            request.join()
        self.assertEqual([201, 409], sorted(statuses))
        self.assertEqual(1, store.confirmed_for(R7, DateRange(date(2026, 11, 12), date(2026, 11, 14))))

    def test_the_store_refuses_an_overlapping_save_without_the_pre_check(self):
        # What the exclusion constraint does in PostgreSQL, the list store does too: save itself refuses.
        store = InMemoryReservationStore()
        store.save(Reservation("R101", Guest("Maya", "maya@example.com"), R7,
                               DateRange(date(2026, 11, 12), date(2026, 11, 14))))
        with self.assertRaises(OverlapRejected):
            store.save(Reservation("R102", Guest("Omar", "omar@example.com"), R7,
                                   DateRange(date(2026, 11, 13), date(2026, 11, 15))))
        self.assertEqual(1, store.confirmed_for(R7, DateRange(date(2026, 11, 12), date(2026, 11, 15))))


class DepositTests(unittest.TestCase):
    """P12b: a booking takes 120 EUR a night from the guest's account, or is not made."""

    def test_a_booking_takes_the_deposit(self):
        payments = InMemoryPaymentService(STARTING_BALANCES)
        client = new_client(payments=payments)

        booked = client.post("/reservations", json=MAYA)  # R7, 12-14 November: two nights

        self.assertEqual(201, booked.status_code)
        self.assertEqual({"R101": Decimal(240)}, payments.taken)
        self.assertEqual(Decimal(260), payments.balances["maya@example.com"], "500 - 240")

    def test_a_declined_deposit_books_nothing(self):
        payments = InMemoryPaymentService(STARTING_BALANCES)
        store = InMemoryReservationStore()
        client = new_client(store, payments=payments)

        # Ali has 100 EUR in his account; two nights cost 240.
        refused = client.post("/reservations", json=dict(MAYA, guestName="Ali", guestEmail="ali@example.com"))

        self.assertEqual(402, refused.status_code)
        self.assertEqual("DepositDeclined", refused.json()["title"])
        self.assertEqual(0, store.count(), "no booking was saved")
        self.assertEqual(Decimal(100), payments.balances["ali@example.com"], "and no money was taken")

    def test_payments_that_do_not_answer_book_nothing(self):
        class Unreachable:
            def take_deposit(self, reservation_id, guest_email, amount):
                return PaymentStatus.UNAVAILABLE

        store = InMemoryReservationStore()
        client = new_client(store, payments=Unreachable())

        refused = client.post("/reservations", json=MAYA)

        self.assertEqual(503, refused.status_code)
        self.assertEqual("NotBooked", refused.json()["title"])
        self.assertEqual(0, store.count())
        self.assertNotIn("hotel-wrote-at", refused.cookies)

    def test_a_commit_that_fails_to_promise_answers_503_not_booked(self):
        @contextmanager
        def unit_of_work():
            yield BookingService([R7, R8], InMemoryReservationStore(), InMemoryPaymentService(STARTING_BALANCES),
                                 EmailNotificationSender(), idempotency=TestIdempotencyStore())
            raise NotBooked("The two databases could not both promise to commit, so nothing was booked.")

        client = TestClient(create_app([R7, R8], unit_of_work, Stats(), AvailabilityCache(InMemoryKeyValueStore())))

        refused = client.post("/reservations", json=MAYA)

        self.assertEqual(503, refused.status_code)
        self.assertEqual("NotBooked", refused.json()["title"])
        self.assertNotIn("hotel-wrote-at", refused.cookies)


if __name__ == "__main__":
    unittest.main()

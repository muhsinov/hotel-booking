import unittest

from hotel_booking.retry import retry


class RetryTests(unittest.TestCase):
    def test_success_after_three_transient_failures_uses_exponential_delays(self):
        now = 0.0
        delays = []
        calls = []

        def sleep(seconds):
            nonlocal now
            delays.append(round(seconds, 3))
            now += seconds

        def attempt(remaining):
            calls.append(remaining)
            if len(calls) < 4:
                raise TimeoutError
            return "created"

        result = retry(attempt, budget_seconds=3, sleep=sleep, clock=lambda: now, jitter=lambda upper: upper)
        self.assertEqual("created", result)
        self.assertEqual([0.1, 0.2, 0.4], delays)

    def test_retry_exhausts_the_deadline_without_starting_another_attempt(self):
        now = 0.0
        calls = []

        def sleep(seconds):
            nonlocal now
            now += seconds

        def attempt(remaining):
            calls.append(remaining)
            raise TimeoutError

        with self.assertRaises(TimeoutError):
            retry(attempt, budget_seconds=0.35, sleep=sleep, clock=lambda: now, jitter=lambda upper: upper)
        self.assertEqual(3, len(calls))
        self.assertAlmostEqual(0.3, now)

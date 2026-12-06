"""P12b: the two-phase commit coordinator, tested with databases that only write down what they were asked."""
import unittest

from sqlalchemy import create_engine, text
from sqlalchemy.pool import QueuePool

from hotel_booking.api_commit import (
    DecisionNotWritten, Outcome, PostgresDecisionLog, PostgresParticipant, SetupMissing, TwoPhaseCommit,
    check_setup, has_decisions_table, settle,
)


class RecordingDatabase:
    """A participant that records each message in the SQL a real one would run, and votes as told."""

    def __init__(self, name: str, events: list[str], votes_yes: bool = True, fails_to_commit: bool = False) -> None:
        self.name = name
        self._events = events
        self._votes_yes = votes_yes
        self._fails_to_commit = fails_to_commit

    def prepare(self, gid: str) -> bool:
        self._events.append(f"PREPARE TRANSACTION '{gid}'")
        return self._votes_yes

    def commit_prepared(self, gid: str) -> bool:
        self._events.append(f"COMMIT PREPARED '{gid}'")
        return not self._fails_to_commit

    def rollback_prepared(self, gid: str) -> None:
        self._events.append(f"ROLLBACK PREPARED '{gid}'")


class RecordingLog:
    def __init__(self, events: list[str], works: bool = True) -> None:
        self._events = events
        self._works = works

    def write(self, transaction: str, decision: str) -> bool:
        if not self._works:
            return False
        self._events.append(f"decisions: {transaction} {decision}")
        return True


class TwoPhaseCommitTests(unittest.TestCase):
    def test_the_decision_is_written_before_anybody_is_told_to_commit(self) -> None:
        events: list[str] = []
        coordinator = TwoPhaseCommit(RecordingLog(events))

        outcome = coordinator.commit("R101", [RecordingDatabase("booking", events), RecordingDatabase("payment", events)])

        self.assertEqual(Outcome.COMMITTED, outcome)
        self.assertEqual([
            "PREPARE TRANSACTION 'booking-R101'",
            "PREPARE TRANSACTION 'payment-R101'",
            "decisions: R101 commit",
            "COMMIT PREPARED 'booking-R101'",
            "COMMIT PREPARED 'payment-R101'",
        ], events)

    def test_a_no_from_payments_undoes_the_promise_of_bookings(self) -> None:
        events: list[str] = []
        coordinator = TwoPhaseCommit(RecordingLog(events))

        outcome = coordinator.commit("R101", [RecordingDatabase("booking", events),
                                              RecordingDatabase("payment", events, votes_yes=False)])

        self.assertEqual(Outcome.ABORTED, outcome)
        # The payments database is told to undo too: its promise may have landed even if its answer
        # did not. Nobody is ever told to commit.
        self.assertEqual([
            "PREPARE TRANSACTION 'booking-R101'",
            "PREPARE TRANSACTION 'payment-R101'",
            "decisions: R101 abort",
            "ROLLBACK PREPARED 'booking-R101'",
            "ROLLBACK PREPARED 'payment-R101'",
        ], events)

    def test_a_failed_decision_write_raises_and_commits_nothing(self) -> None:
        events: list[str] = []
        coordinator = TwoPhaseCommit(RecordingLog(events, works=False))

        with self.assertRaises(DecisionNotWritten):
            coordinator.commit("R101", [RecordingDatabase("booking", events), RecordingDatabase("payment", events)])

        # Both stay prepared: it is unknown whether the decision was written, so a person decides.
        self.assertEqual(["PREPARE TRANSACTION 'booking-R101'", "PREPARE TRANSACTION 'payment-R101'"], events)

    def test_a_no_from_the_first_database_means_the_second_is_never_asked(self) -> None:
        events: list[str] = []
        coordinator = TwoPhaseCommit(RecordingLog(events))

        outcome = coordinator.commit("R101", [RecordingDatabase("booking", events, votes_yes=False),
                                              RecordingDatabase("payment", events)])

        self.assertEqual(Outcome.ABORTED, outcome)
        self.assertEqual(["PREPARE TRANSACTION 'booking-R101'", "decisions: R101 abort",
                          "ROLLBACK PREPARED 'booking-R101'"], events)

    def test_a_commit_that_does_not_go_through_is_never_undone(self) -> None:
        events: list[str] = []
        coordinator = TwoPhaseCommit(RecordingLog(events))

        outcome = coordinator.commit("R101", [RecordingDatabase("booking", events, fails_to_commit=True),
                                              RecordingDatabase("payment", events)])

        self.assertEqual(Outcome.COMMITTED, outcome)  # the decision is commit: finished later, by hand
        self.assertEqual("COMMIT PREPARED 'payment-R101'", events[-1])
        self.assertFalse([e for e in events if e.startswith("ROLLBACK")])


class SettleTests(unittest.TestCase):
    """The unit of work's choice at the end of a request: one database, or both through the coordinator."""

    def run_settle(self, taken_for, saved):
        events: list[str] = []
        coordinator = TwoPhaseCommit(RecordingLog(events))
        outcome = settle(coordinator, taken_for, saved, lambda: events.append("hotel commit"),
                         lambda: [RecordingDatabase("booking", events), RecordingDatabase("payment", events)])
        return outcome, events

    def test_no_deposit_commits_the_hotel_database_alone(self) -> None:  # a cancel, or a replay of a key
        outcome, events = self.run_settle(None, lambda reservation_id: False)
        self.assertIsNone(outcome)
        self.assertEqual(["hotel commit"], events)

    def test_a_booking_refused_after_its_deposit_commits_the_hotel_database_alone(self) -> None:
        outcome, events = self.run_settle("R101", lambda reservation_id: False)
        self.assertIsNone(outcome)
        self.assertEqual(["hotel commit"], events)  # nobody is told to prepare: payments rolls back with its session

    def test_a_saved_booking_with_a_deposit_goes_through_both_databases(self) -> None:
        outcome, events = self.run_settle("R101", lambda reservation_id: reservation_id == "R101")
        self.assertEqual(Outcome.COMMITTED, outcome)
        self.assertNotIn("hotel commit", events)
        self.assertEqual("PREPARE TRANSACTION 'booking-R101'", events[0])


class PoolTimeoutTests(unittest.TestCase):
    """The coordinator's pools have two connections: a timeout waiting for one is a no, not a crash."""

    def exhausted_engine(self):
        engine = create_engine("sqlite://", poolclass=QueuePool, pool_size=1, max_overflow=0, pool_timeout=0.05)
        self.held = engine.connect()
        self.addCleanup(self.held.close)
        return engine

    def test_the_decision_log_answers_false(self) -> None:
        self.assertFalse(PostgresDecisionLog(self.exhausted_engine()).write("R101", "commit"))

    def test_commit_prepared_answers_false(self) -> None:
        participant = PostgresParticipant("booking", None, self.exhausted_engine())
        self.assertFalse(participant.commit_prepared("booking-R101"))

    def test_rollback_prepared_does_not_raise(self) -> None:
        PostgresParticipant("booking", None, self.exhausted_engine()).rollback_prepared("booking-R101")


class SetupCheckTests(unittest.TestCase):
    """The app refuses to start when a booking could only end as two stuck promises."""

    def test_a_ready_setup_passes(self) -> None:
        check_setup(True, {"hotel": 10, "payments": 10})

    def test_a_missing_decisions_table_names_the_script_to_run(self) -> None:
        with self.assertRaises(SetupMissing) as caught:
            check_setup(False, {"hotel": 10, "payments": 10})
        self.assertIn("db/p12b-decisions.sql", str(caught.exception))

    def test_a_database_without_prepared_transactions_is_named(self) -> None:
        with self.assertRaises(SetupMissing) as caught:
            check_setup(True, {"hotel": 10, "payments": 0})
        self.assertIn("payments", str(caught.exception))
        self.assertIn("max_prepared_transactions", str(caught.exception))
        self.assertNotIn("hotel database", str(caught.exception))

    def test_the_decisions_table_is_found_only_when_it_exists(self) -> None:
        engine = create_engine("sqlite://")
        self.assertFalse(has_decisions_table(engine))
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE decisions (reservation_id text PRIMARY KEY)"))
        self.assertTrue(has_decisions_table(engine))


if __name__ == "__main__":
    unittest.main()

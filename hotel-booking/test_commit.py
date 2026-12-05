"""P12b: the two-phase commit coordinator, tested with databases that only write down what they were asked."""
import unittest

from hotel_booking.api_commit import DecisionNotWritten, Outcome, TwoPhaseCommit


class RecordingDatabase:
    """A participant that records each message in the SQL a real one would run, and votes as told."""

    def __init__(self, name: str, events: list[str], votes_yes: bool = True) -> None:
        self.name = name
        self._events = events
        self._votes_yes = votes_yes

    def prepare(self, gid: str) -> bool:
        self._events.append(f"PREPARE TRANSACTION '{gid}'")
        return self._votes_yes

    def commit_prepared(self, gid: str) -> bool:
        self._events.append(f"COMMIT PREPARED '{gid}'")
        return True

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


if __name__ == "__main__":
    unittest.main()

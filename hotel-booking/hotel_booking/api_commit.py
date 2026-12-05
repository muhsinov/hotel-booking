"""Two-phase commit for a booking and its deposit (P12b).

Outside the four modules, like api_cache.py: it uses no module's internals. main.py wires the
PostgreSQL participants and the decisions table into TwoPhaseCommit.
"""
from __future__ import annotations

from enum import Enum
from typing import Callable, Protocol


class Outcome(Enum):
    COMMITTED = "committed"
    ABORTED = "aborted"


class DecisionNotWritten(Exception):
    """Both databases promised, but the decision could not be written: it is unknown whether it was.
    Both stay prepared until a person reads the decisions table and finishes them."""

    def __init__(self, transaction: str) -> None:
        super().__init__(f"The decision for {transaction} was not written.")
        self.transaction = transaction


class Participant(Protocol):
    """One database in the two-phase commit. Its global transaction is "<name>-<transaction>"."""

    name: str

    def prepare(self, gid: str) -> bool: ...
    def commit_prepared(self, gid: str) -> bool: ...
    def rollback_prepared(self, gid: str) -> None: ...


class DecisionLog(Protocol):
    """The coordinator's notebook: written, and durable, before anybody is told to finish."""

    def write(self, transaction: str, decision: str) -> bool: ...


class TwoPhaseCommit:
    def __init__(self, log: DecisionLog, between_phases: Callable[[str], None] = lambda transaction: None) -> None:
        self._log = log
        # Called after the decision is written and before anybody is told. HOTEL_CRASH_BETWEEN_PHASES
        # makes main.py stop the process there (Step 5); otherwise it does nothing.
        self._between_phases = between_phases

    def commit(self, transaction: str, participants: list[Participant]) -> Outcome:
        """Commits the work every participant holds for this request, or none of it.

        transaction names the job (R101); each participant's global transaction is
        "<its name>-<transaction>", booking-R101 and payment-R101.
        """
        # Phase one: everybody promises, or nobody commits.
        asked: list[Participant] = []
        for participant in participants:
            asked.append(participant)
            if not participant.prepare(f"{participant.name}-{transaction}"):
                self._abort(transaction, asked)
                return Outcome.ABORTED

        # The decision, before anybody is told. If it cannot be written, it is unknown whether it was:
        # both stay prepared, and a person decides.
        if not self._log.write(transaction, "commit"):
            names = " and ".join(f"{participant.name}-{transaction}" for participant in participants)
            print(f"Not finished: {names} are prepared and the decision for {transaction} may not be written; "
                  "read the decisions table and finish both by hand (docs/two-databases.md).")
            raise DecisionNotWritten(transaction)
        self._between_phases(transaction)

        # Phase two: a participant that promised may not refuse, and the decision may not be taken
        # back. One that does not answer is finished later, by hand - never undone.
        for participant in participants:
            gid = f"{participant.name}-{transaction}"
            if not participant.commit_prepared(gid):
                print(f"Not finished: COMMIT PREPARED '{gid}' did not go through. The decision is commit, "
                      "so finish it by hand (docs/two-databases.md).")
        return Outcome.COMMITTED

    def _abort(self, transaction: str, asked: list[Participant]) -> None:
        # Nobody was told to commit, so undoing is safe. The row is for people reading the log: with
        # no row at all the answer would be the same, because "commit" is always written first.
        self._log.write(transaction, "abort")
        # Every participant that was asked, the one that did not promise included: if its answer was
        # lost on the way back, its promise may have landed.
        for participant in asked:
            participant.rollback_prepared(f"{participant.name}-{transaction}")

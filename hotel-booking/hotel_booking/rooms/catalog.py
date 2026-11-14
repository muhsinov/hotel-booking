"""Rooms' public types: a room and the promise to list the rooms the hotel sells."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Room:
    number: str
    type: str


class RoomCatalog(Protocol):
    """Which rooms the hotel sells. Today a list; from P07 a database table."""

    def all(self) -> list[Room]: ...

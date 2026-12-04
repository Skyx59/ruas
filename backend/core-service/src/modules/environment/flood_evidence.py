from datetime import datetime
from typing import Protocol


class FloodEvidence(Protocol):
    def prepare(self) -> None:
        """Refresh cached evidence if needed. Called outside write transactions."""

    def corroborates(self, latitude: float, longitude: float, at: datetime) -> bool:
        """True when PetaBencana has a flood report within 300 m and 1 hour of `at`."""


class NoFloodEvidence:
    """No external flood data: no incident is verified by it. Kept for tests and as a fallback."""

    def prepare(self) -> None:
        return None

    def corroborates(self, latitude: float, longitude: float, at: datetime) -> bool:
        return False

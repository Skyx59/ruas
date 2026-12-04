import logging
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger("ruas")


@dataclass(frozen=True)
class ReportSubmitted:
    report_id: str
    incident_id: str
    owner_id: str
    at: datetime


@dataclass(frozen=True)
class IncidentStatusChanged:
    incident_id: str
    previous: str | None
    current: str
    at: datetime


@dataclass(frozen=True)
class ReportModerated:
    report_id: str
    incident_id: str | None
    owner_id: str | None
    moderator_id: str
    reason: str
    at: datetime


@dataclass(frozen=True)
class CertificationCompleted:
    user_id: str
    session_id: str
    guide_version: str
    passed: bool
    at: datetime


@dataclass(frozen=True)
class SubscriptionActivated:
    user_id: str
    transaction_id: str
    plan: str
    active_until: datetime
    at: datetime


class EventBus:
    """Synchronous in-process domain events.

    Handlers run in the publishing request after its transaction has committed. A failing
    handler is logged and does not undo the committed change or stop other handlers.
    """

    def __init__(self) -> None:
        self._handlers: dict[type, list[Callable]] = defaultdict(list)

    def subscribe(self, event_type: type, handler: Callable) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: object) -> None:
        for handler in list(self._handlers[type(event)]):
            try:
                handler(event)
            except Exception:
                logger.exception("Domain event handler failed for %s", type(event).__name__)

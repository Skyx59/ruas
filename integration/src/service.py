from collections.abc import Mapping
from datetime import UTC, datetime

from .constants import SESSION_REUSE_WINDOW
from .core_client import CoreClient
from .errors import ServiceError
from .lumiseal import LumiSealAdapter, SessionResult
from .models import Certification, CertificationSession, SessionStatus, WebhookAck
from .sessions import SessionRecord, SessionStore


class CertificationService:
    def __init__(self, core: CoreClient, lumiseal: LumiSealAdapter, store: SessionStore,
                 public_base_url: str | None) -> None:
        self.core = core
        self.lumiseal = lumiseal
        self.store = store
        self.callback_url = f"{public_base_url}/api/webhooks/lumiseal" if public_base_url else None

    @staticmethod
    def _session(record: SessionRecord) -> CertificationSession:
        return CertificationSession(session_id=record.session_id, session_url=record.session_url,
                                    guide_version=record.guide_version, created_at=record.created_at)

    def start(self, token: str) -> tuple[CertificationSession, bool]:
        """Create a LumiSeal session on the current guide PDF. Returns (session, created)."""
        user = self.core.current_user(token)
        self.lumiseal.ensure_configured()
        guide = self.core.guide()
        now = datetime.now(UTC)
        state = self.core.certification(token)
        if state.status == "certified" and state.guide_version == guide.version:
            raise ServiceError(409, "This account is already certified for the current guide version.")
        if state.status == "failed" and state.retry_available_at and now < state.retry_available_at:
            raise ServiceError(409, f"A failed attempt can be retried after {state.retry_available_at.isoformat()}.")
        existing = self.store.open_session(user.id, guide.version, now - SESSION_REUSE_WINDOW)
        if existing is not None:
            return self._session(existing), False
        session = self.lumiseal.create_session(
            reference=user.id, guide_version=guide.version, guide_pdf_url=guide.pdf_url, callback_url=self.callback_url,
        )
        record = SessionRecord(session_id=session.id, user_id=user.id, guide_version=guide.version,
                               session_url=session.url, created_at=now, forwarded_at=None)
        self.store.add(record)
        return self._session(record), True

    def _forward(self, record: SessionRecord, result: SessionResult) -> Certification:
        if result.score is None:
            raise ServiceError(502, "LumiSeal reported a completed session without a score.")
        body = self.core.submit_certification({
            "session_id": record.session_id, "user_id": record.user_id, "guide_version": record.guide_version,
            "score": result.score, "misconceptions": list(result.misconceptions),
        })
        self.store.mark_forwarded(record.session_id, datetime.now(UTC))
        return Certification.model_validate(body)

    def status(self, token: str, session_id: str) -> SessionStatus:
        """Session status read from LumiSeal; a completed result is forwarded to the core (the
        fallback when the webhook does not arrive)."""
        user = self.core.current_user(token)
        record = self.store.find(session_id)
        if record is None or record.user_id != user.id:
            raise ServiceError(404, "Session not found.")
        result = self.lumiseal.get_session(session_id)
        certification = self._forward(record, result) if result.status == "completed" else None
        return SessionStatus(session_id=session_id, status=result.status, guide_version=record.guide_version,
                             session_url=record.session_url, certification=certification)

    def webhook(self, body: bytes, headers: Mapping[str, str]) -> WebhookAck:
        if not self.lumiseal.verify_webhook(body, headers):
            raise ServiceError(401, "Invalid webhook signature.")
        result = self.lumiseal.parse_webhook(body)
        record = self.store.find(result.session_id)
        if record is None:
            raise ServiceError(404, "Session not found.")
        certification = self._forward(record, result) if result.status == "completed" else None
        return WebhookAck(session_id=result.session_id, status=result.status, certification=certification)

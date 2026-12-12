from datetime import UTC, datetime
from uuid import uuid4

from .constants import (
    KEY_CONCEPTS,
    LUMISEAL_SESSION_MINUTES,
    MAX_USER_MESSAGES,
    MIN_USER_MESSAGES_TO_FINISH,
    TEACHING_DIFFICULTY,
    TEACHING_OBJECTIVES,
    TEACHING_TOPIC,
)
from .core_client import CoreClient, CoreUser
from .errors import ServiceError
from .lumiseal import LumiSealAdapter
from .models import Certification, CertificationSession, Feedback, FinishResult, TeachingMessage
from .sessions import SessionRecord, SessionStore


def _topic(guide_version: str) -> str:
    return f"{TEACHING_TOPIC} versi {guide_version}"


class CertificationService:
    """Reporter certification through LumiSeal's partner sessions (learning by teaching).

    The reporter explains the RUAS reporting guide to LumiSeal's AI student in a partner session
    opened with the RUAS API key. Each explanation is relayed to LumiSeal; when the reporter
    finishes, LumiSeal scores the session and this service forwards the overall score to the RUAS
    core, which decides whether the reporter passes. Scores come only from LumiSeal, read by this
    server, so the app cannot submit its own score. LumiSeal gets a random participant reference,
    never the reporter's identity.
    """

    def __init__(self, core: CoreClient, lumiseal: LumiSealAdapter, store: SessionStore) -> None:
        self.core = core
        self.lumiseal = lumiseal
        self.store = store

    @staticmethod
    def _explanations(messages: list[dict]) -> int:
        return sum(1 for message in messages if message["sender"] == "user")

    def _view(self, record: SessionRecord) -> CertificationSession:
        messages = ([record.opening] if record.opening else []) + record.messages
        return CertificationSession(
            session_id=record.session_id, guide_version=record.guide_version, status=record.status,
            topic=_topic(record.guide_version), objectives=TEACHING_OBJECTIVES,
            messages=[TeachingMessage(id=m["id"], sender=m["sender"], text=m["text"], created_at=m["createdAt"],
                                      reply_type=m.get("replyType")) for m in messages],
            explanations=self._explanations(record.messages), max_explanations=MAX_USER_MESSAGES,
            min_explanations_to_finish=MIN_USER_MESSAGES_TO_FINISH, created_at=record.created_at,
            expires_at=record.expires_at,
        )

    def _owned(self, user: CoreUser, session_id: str) -> SessionRecord:
        record = self.store.find(session_id)
        if record is None or record.user_id != user.id:
            raise ServiceError(404, "Session not found.")
        return record

    @staticmethod
    def _ensure_open(record: SessionRecord) -> None:
        if record.status != "active":
            raise ServiceError(409, "This session is already finished.")
        if datetime.now(UTC) >= record.expires_at:
            raise ServiceError(409, "This session has expired; start a new session.")

    def start(self, token: str) -> tuple[CertificationSession, bool]:
        """A LumiSeal partner session on the current guide version. Returns (session, created);
        an active, unexpired session of the account is returned again."""
        user = self.core.current_user(token)
        self.lumiseal.ensure_configured()
        guide = self.core.guide()
        now = datetime.now(UTC)
        state = self.core.certification(token)
        if state.status == "certified" and state.guide_version == guide.version:
            raise ServiceError(409, "This account is already certified for the current guide version.")
        if state.status == "failed" and state.retry_available_at and now < state.retry_available_at:
            raise ServiceError(409, f"A failed attempt can be retried after {state.retry_available_at.isoformat()}.")
        existing = self.store.active_session(user.id, guide.version, now)
        if existing is not None:
            return self._view(existing), False
        partner = self.lumiseal.create_session(
            participant_ref=f"ruas-{uuid4().hex}", topic=_topic(guide.version), objectives=TEACHING_OBJECTIVES,
            difficulty=TEACHING_DIFFICULTY, guide_version=guide.version, guide_pdf_url=guide.pdf_url,
            key_concepts=KEY_CONCEPTS, expires_in_minutes=LUMISEAL_SESSION_MINUTES,
        )
        opening = self.lumiseal.opening(session_id=partner.id, topic=_topic(guide.version), objectives=TEACHING_OBJECTIVES,
                                        difficulty=TEACHING_DIFFICULTY)
        record = SessionRecord(
            session_id=partner.id, user_id=user.id, guide_version=guide.version, status="active",
            messages=partner.messages, session_url=partner.session_url, expires_at=partner.expires_at,
            opening=opening, created_at=now, updated_at=now, completed_at=None,
        )
        self.store.add(record)
        return self._view(record), True

    def get(self, token: str, session_id: str) -> CertificationSession:
        return self._view(self._owned(self.core.current_user(token), session_id))

    def explain(self, token: str, session_id: str, text: str) -> CertificationSession:
        """Send one explanation; LumiSeal returns the transcript with Lumi's follow-up question."""
        user = self.core.current_user(token)
        record = self._owned(user, session_id)
        self._ensure_open(record)
        if self._explanations(record.messages) >= MAX_USER_MESSAGES:
            raise ServiceError(409, "The explanation limit for this session is reached; finish the session to be assessed.")
        partner = self.lumiseal.reply(record.session_id, text)
        self.store.update_messages(record.session_id, partner.messages, datetime.now(UTC))
        return self._view(self.store.find(record.session_id))

    def finish(self, token: str, session_id: str) -> FinishResult:
        """Have LumiSeal score the session and record the result in the core."""
        user = self.core.current_user(token)
        record = self._owned(user, session_id)
        if record.status != "active":
            raise ServiceError(409, "This session is already finished.")
        # Expiry is left to LumiSeal here: a session it already scored (finish retried after a
        # core failure) still returns its result after the expiry time.
        if self._explanations(record.messages) < MIN_USER_MESSAGES_TO_FINISH:
            raise ServiceError(409, f"Send at least {MIN_USER_MESSAGES_TO_FINISH} explanations before finishing.")
        partner = self.lumiseal.complete(record.session_id)
        assessment = partner.assessment
        self.store.update_messages(record.session_id, partner.messages, datetime.now(UTC))
        # The core passes a reporter on the score; LumiSeal's misconceptions are returned as
        # feedback and not sent (decision of 9 December 2026). Completing again at LumiSeal returns
        # the same result, so a finish retried after a core failure records the same score.
        body = self.core.submit_certification({
            "session_id": record.session_id, "user_id": record.user_id, "guide_version": record.guide_version,
            "score": assessment.overall, "misconceptions": [],
        })
        self.store.complete(record.session_id, datetime.now(UTC))
        return FinishResult(
            session=self._view(self.store.find(record.session_id)),
            certification=Certification.model_validate(body),
            feedback=Feedback(
                overall=assessment.overall, conceptual_accuracy=assessment.conceptual_accuracy,
                completeness=assessment.completeness, clarity=assessment.clarity, use_of_examples=assessment.use_of_examples,
                misconceptions=list(assessment.misconceptions), misconception_codes=list(partner.misconception_codes),
                concepts_to_improve=list(assessment.concepts_to_improve), recommendations=list(assessment.recommendations),
            ),
        )

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from .constants import (
    MAX_USER_MESSAGES,
    MIN_USER_MESSAGES_TO_FINISH,
    SESSION_REUSE_WINDOW,
    TEACHING_DIFFICULTY,
    TEACHING_OBJECTIVES,
    TEACHING_TOPIC,
)
from .core_client import CoreClient, CoreUser
from .errors import ServiceError
from .lumiseal import LumiSealAdapter, StudentReply
from .models import Certification, CertificationSession, Feedback, FinishResult, TeachingMessage
from .sessions import SessionRecord, SessionStore


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _student_message(reply: StudentReply, at: datetime) -> dict:
    message = {"id": f"m-{uuid4().hex[:12]}", "sender": "student", "text": reply.text, "createdAt": _stamp(at)}
    if reply.reply_type:
        message["replyType"] = reply.reply_type
    return message


class CertificationService:
    """Reporter certification through LumiSeal (learning by teaching).

    The reporter explains the RUAS reporting guide to LumiSeal's AI student. This service keeps
    the transcript, relays each explanation to LumiSeal, asks LumiSeal to assess the whole
    transcript when the reporter finishes, and forwards the overall score to the RUAS core, which
    decides whether the reporter passes. Scores come only from LumiSeal, called from this server
    with the stored transcript, so the app cannot submit its own score.
    """

    def __init__(self, core: CoreClient, lumiseal: LumiSealAdapter, store: SessionStore) -> None:
        self.core = core
        self.lumiseal = lumiseal
        self.store = store

    @staticmethod
    def _lumiseal_session(record: SessionRecord) -> dict:
        return {"id": record.session_id, "topic": f"{TEACHING_TOPIC} versi {record.guide_version}",
                "objectives": TEACHING_OBJECTIVES, "difficulty": TEACHING_DIFFICULTY}

    @staticmethod
    def _explanations(messages: list[dict]) -> int:
        return sum(1 for message in messages if message["sender"] == "user")

    def _view(self, record: SessionRecord) -> CertificationSession:
        return CertificationSession(
            session_id=record.session_id, guide_version=record.guide_version, status=record.status,
            topic=f"{TEACHING_TOPIC} versi {record.guide_version}", objectives=TEACHING_OBJECTIVES,
            messages=[TeachingMessage(id=m["id"], sender=m["sender"], text=m["text"], created_at=m["createdAt"],
                                      reply_type=m.get("replyType")) for m in record.messages],
            explanations=self._explanations(record.messages), max_explanations=MAX_USER_MESSAGES,
            min_explanations_to_finish=MIN_USER_MESSAGES_TO_FINISH, created_at=record.created_at,
        )

    def _owned(self, user: CoreUser, session_id: str) -> SessionRecord:
        record = self.store.find(session_id)
        if record is None or record.user_id != user.id:
            raise ServiceError(404, "Session not found.")
        return record

    def start(self, token: str) -> tuple[CertificationSession, bool]:
        """A session on the current guide version, opened by Lumi's first question.
        Returns (session, created); an active session with recent activity is returned again."""
        user = self.core.current_user(token)
        self.lumiseal.ensure_configured()
        guide = self.core.guide()
        now = datetime.now(UTC)
        state = self.core.certification(token)
        if state.status == "certified" and state.guide_version == guide.version:
            raise ServiceError(409, "This account is already certified for the current guide version.")
        if state.status == "failed" and state.retry_available_at and now < state.retry_available_at:
            raise ServiceError(409, f"A failed attempt can be retried after {state.retry_available_at.isoformat()}.")
        existing = self.store.active_session(user.id, guide.version, now - SESSION_REUSE_WINDOW)
        if existing is not None:
            return self._view(existing), False
        record = SessionRecord(session_id=f"ruas-{uuid4()}", user_id=user.id, guide_version=guide.version,
                               status="active", messages=[], created_at=now, updated_at=now, completed_at=None)
        opening = self.lumiseal.reply(self._lumiseal_session(record), [])
        record = replace(record, messages=[_student_message(opening, now)])
        self.store.add(record)
        return self._view(record), True

    def get(self, token: str, session_id: str) -> CertificationSession:
        return self._view(self._owned(self.core.current_user(token), session_id))

    def explain(self, token: str, session_id: str, text: str) -> CertificationSession:
        """Send one explanation; Lumi's follow-up question is added to the transcript."""
        user = self.core.current_user(token)
        record = self._owned(user, session_id)
        if record.status != "active":
            raise ServiceError(409, "This session is already finished.")
        if self._explanations(record.messages) >= MAX_USER_MESSAGES:
            raise ServiceError(409, "The explanation limit for this session is reached; finish the session to be assessed.")
        now = datetime.now(UTC)
        explanation = {"id": f"m-{uuid4().hex[:12]}", "sender": "user", "text": text, "createdAt": _stamp(now)}
        reply = self.lumiseal.reply(self._lumiseal_session(record), record.messages + [explanation])
        if not self.store.append(record.session_id, len(record.messages), [explanation, _student_message(reply, datetime.now(UTC))], now):
            raise ServiceError(409, "The session changed meanwhile; reload it and try again.")
        return self._view(self.store.find(record.session_id))

    def finish(self, token: str, session_id: str) -> FinishResult:
        """Assess the transcript with LumiSeal and record the result in the core."""
        user = self.core.current_user(token)
        record = self._owned(user, session_id)
        if record.status != "active":
            raise ServiceError(409, "This session is already finished.")
        if self._explanations(record.messages) < MIN_USER_MESSAGES_TO_FINISH:
            raise ServiceError(409, f"Send at least {MIN_USER_MESSAGES_TO_FINISH} explanations before finishing.")
        assessment = self.lumiseal.evaluate(self._lumiseal_session(record), record.messages)
        # LumiSeal misconceptions are free text, not RUAS concept codes, so none are sent: the core
        # decides on the overall score (decision of 9 December 2026). They are returned as feedback.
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
                misconceptions=list(assessment.misconceptions), concepts_to_improve=list(assessment.concepts_to_improve),
                recommendations=list(assessment.recommendations),
            ),
        )

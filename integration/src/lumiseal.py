"""LumiSeal adapter. The only place that knows LumiSeal's API.

Kontrak dari OpenAPI LumiSeal 0.4.0 (https://navyseal.stei.site/api/docs), Partner Open Host
Service `/v1` dengan header `X-API-Key`, dicek dan diuji langsung pada 9 Desember 2026:

- POST /v1/sessions: {participantRef, topic, objectives, difficulty, guideVersion, guidePdfUrl,
  keyConcepts, expiresInMinutes} -> 201 {session}. Sesi baru berstatus `pending` dan transkripnya
  kosong (Lumi tidak membuka dengan pertanyaan).
- POST /v1/sessions/{id}/reply: {text} -> {reply: {text, replyType}, session}. 409 bila sesi sudah
  tidak `pending` atau kedaluwarsa.
- POST /v1/sessions/{id}/complete -> {session, webhookDelivery}. Sesi `completed` memuat `score`,
  `assessment` (overall, conceptualAccuracy, completeness, clarity, useOfExamples, misconceptions[],
  conceptsToImprove[], recommendations[]) dan `misconceptionCodes` (diambil dari `keyConcepts`).
  Memanggil ulang sesi yang sudah selesai mengembalikan hasil yang sama.
- Error berbentuk {"error": "<teks>"}; 401 key salah, 404 sesi tidak ada, 429 kuota harian habis.
- POST /v1/student/reply (stateless, X-API-Key) dengan `messages` kosong menghasilkan sapaan pembuka Lumi.
  Sesi mitra sendiri tidak membuka percakapan, jadi sapaan ini diambil terpisah saat sesi dibuat.

Webhook (`callbackUrl`) tidak dipakai: hasil dibaca langsung dari respons `complete`, dan format
tanda tangan webhook tidak terdokumentasi di OpenAPI.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from .constants import LUMISEAL_TIMEOUT_SECONDS
from .errors import ContractUnavailable, ServiceError
from .http import Send, UpstreamError

REPLY_TYPES = ("clarify", "probe-deeper", "ask-example", "check-understanding", "wrap-up")
SENDERS = ("user", "student")


@dataclass(frozen=True)
class Assessment:
    overall: float
    conceptual_accuracy: float | None = None
    completeness: float | None = None
    clarity: float | None = None
    use_of_examples: float | None = None
    misconceptions: tuple[str, ...] = field(default_factory=tuple)
    concepts_to_improve: tuple[str, ...] = field(default_factory=tuple)
    recommendations: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class PartnerSession:
    id: str
    status: str
    messages: list[dict]
    expires_at: datetime
    session_url: str | None
    assessment: Assessment | None = None
    misconception_codes: tuple[str, ...] = field(default_factory=tuple)


def _score(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100 else None


def _texts(value: Any) -> tuple[str, ...]:
    return tuple(item for item in value if isinstance(item, str) and item.strip()) if isinstance(value, list) else ()


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo else None


def _message(value: Any) -> dict | None:
    if not isinstance(value, dict) or value.get("sender") not in SENDERS:
        return None
    text, created = value.get("text"), _time(value.get("createdAt"))
    if not isinstance(value.get("id"), str) or not isinstance(text, str) or created is None:
        return None
    message = {"id": value["id"], "sender": value["sender"], "text": text, "createdAt": created.isoformat()}
    if value.get("replyType") in REPLY_TYPES:
        message["replyType"] = value["replyType"]
    return message


def _assessment(value: Any) -> Assessment | None:
    if not isinstance(value, dict) or _score(value.get("overall")) is None:
        return None
    return Assessment(
        overall=_score(value["overall"]), conceptual_accuracy=_score(value.get("conceptualAccuracy")),
        completeness=_score(value.get("completeness")), clarity=_score(value.get("clarity")),
        use_of_examples=_score(value.get("useOfExamples")), misconceptions=_texts(value.get("misconceptions")),
        concepts_to_improve=_texts(value.get("conceptsToImprove")), recommendations=_texts(value.get("recommendations")),
    )


def _session(body: Any) -> PartnerSession:
    value = body.get("session") if isinstance(body, dict) else None
    if not isinstance(value, dict):
        raise ServiceError(502, "LumiSeal returned a response without a session.")
    messages = value.get("messages")
    expires_at = _time(value.get("expiresAt"))
    if not isinstance(value.get("id"), str) or not value["id"] or not isinstance(messages, list) or expires_at is None:
        raise ServiceError(502, "LumiSeal returned an unexpected session.")
    parsed = [_message(message) for message in messages]
    if any(message is None for message in parsed):
        raise ServiceError(502, "LumiSeal returned an unexpected message in the session.")
    url = value.get("sessionUrl")
    return PartnerSession(
        id=value["id"], status=value.get("status") if isinstance(value.get("status"), str) else "pending",
        messages=parsed, expires_at=expires_at, session_url=url if isinstance(url, str) else None,
        assessment=_assessment(value.get("assessment")), misconception_codes=_texts(value.get("misconceptionCodes")),
    )


def _upstream_message(exc: UpstreamError) -> str | None:
    if isinstance(exc.body, dict) and isinstance(exc.body.get("error"), str):
        return exc.body["error"]
    return None


class LumiSealAdapter:
    def __init__(self, base_url: str | None, api_key: str | None, send: Send) -> None:
        self.base_url = base_url.rstrip("/") if base_url else None
        self.api_key = api_key
        self.send = send

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    def ensure_configured(self) -> None:
        if not self.base_url:
            raise ContractUnavailable("LumiSeal is not configured yet (LUMISEAL_BASE_URL is empty).")
        if not self.api_key:
            raise ContractUnavailable("LumiSeal is not configured yet (LUMISEAL_API_KEY is empty).")

    def _post(self, path: str, body: dict | None = None) -> Any:
        self.ensure_configured()
        try:
            return self.send("POST", f"{self.base_url}{path}", body=body, headers={"X-API-Key": self.api_key},
                             timeout=LUMISEAL_TIMEOUT_SECONDS)
        except UpstreamError as exc:
            if exc.status is None or exc.status >= 500:
                raise ServiceError(503, "LumiSeal cannot be reached right now.") from None
            if exc.status == 429:
                raise ServiceError(503, "LumiSeal's daily quota for RUAS is used up; try again tomorrow.") from None
            if exc.status in (401, 403):
                raise ServiceError(502, "LumiSeal rejected the RUAS API key.") from None
            if exc.status in (404, 409):
                raise ServiceError(409, "This session has ended or expired at LumiSeal; start a new session.") from None
            detail = _upstream_message(exc)
            raise ServiceError(502, f"LumiSeal rejected the request (HTTP {exc.status})" + (f": {detail}" if detail else ".")) from None

    def create_session(self, *, participant_ref: str, topic: str, objectives: str, difficulty: str,
                       guide_version: str, guide_pdf_url: str | None, key_concepts: tuple[str, ...],
                       expires_in_minutes: int) -> PartnerSession:
        """A new partner session (pending, empty transcript)."""
        body = {"participantRef": participant_ref, "topic": topic, "objectives": objectives, "difficulty": difficulty,
                "guideVersion": guide_version, "keyConcepts": list(key_concepts), "expiresInMinutes": expires_in_minutes}
        if guide_pdf_url:
            body["guidePdfUrl"] = guide_pdf_url
        return _session(self._post("/v1/sessions", body))

    def opening(self, *, session_id: str, topic: str, objectives: str, difficulty: str) -> dict | None:
        """Lumi's opening question for a new session, as a transcript message. None when unavailable:
        the session still works, the reporter just starts without a greeting."""
        try:
            body = self._post("/v1/student/reply", {
                "session": {"id": session_id, "topic": topic, "objectives": objectives, "difficulty": difficulty},
                "messages": [],
            })
        except ServiceError:
            return None
        text = body.get("text") if isinstance(body, dict) else None
        if not isinstance(text, str) or not text.strip():
            return None
        message = {"id": f"{session_id}-opening", "sender": "student", "text": text.strip(),
                   "createdAt": datetime.now(UTC).isoformat()}
        if body.get("replyType") in REPLY_TYPES:
            message["replyType"] = body["replyType"]
        return message

    def reply(self, session_id: str, text: str) -> PartnerSession:
        """Send the participant's explanation; the session comes back with Lumi's reply appended."""
        return _session(self._post(f"/v1/sessions/{session_id}/reply", {"text": text}))

    def complete(self, session_id: str) -> PartnerSession:
        """Finish the session; LumiSeal scores it. Safe to call again for a completed session."""
        session = _session(self._post(f"/v1/sessions/{session_id}/complete"))
        if session.status != "completed" or session.assessment is None:
            raise ServiceError(502, "LumiSeal completed the session without a valid assessment.")
        return session

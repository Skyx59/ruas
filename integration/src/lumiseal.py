"""LumiSeal adapter. The only place that knows LumiSeal's API.

Kontrak dari OpenAPI LumiSeal 0.3.0 (https://navyseal.stei.site/api/docs, dicek 9 Desember 2026):

- POST /student/reply: body {session: {id, topic, objectives, difficulty}, messages: [...]}
  -> {text, replyType}. Dengan `messages` kosong, Lumi membuka sesi dengan pertanyaan.
- POST /assessment/evaluate: body sama -> {overall, conceptualAccuracy, completeness, clarity,
  useOfExamples (0-100), misconceptions[], conceptsToImprove[], recommendations[]}.
- Pesan: {id, sender: "user" | "student", text, createdAt (wajib), replyType?}.
- Kedua endpoint tanpa autentikasi dan tanpa penyimpanan di sisi LumiSeal: transkrip disimpan
  layanan ini, lalu dikirim utuh di setiap panggilan.

Miskonsepsi LumiSeal berupa teks bebas, bukan kode konsep, sehingga tidak dipakai untuk aturan
lulus. Keputusan lulus ada di core RUAS berdasarkan skor `overall`.
"""

from dataclasses import dataclass, field
from typing import Any

from .errors import ContractUnavailable, ServiceError
from .http import Send, UpstreamError

REPLY_TYPES = ("clarify", "probe-deeper", "ask-example", "check-understanding", "wrap-up")


@dataclass(frozen=True)
class StudentReply:
    text: str
    reply_type: str | None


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


def _score(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100 else None


def _texts(value: Any) -> tuple[str, ...]:
    return tuple(item for item in value if isinstance(item, str) and item.strip()) if isinstance(value, list) else ()


class LumiSealAdapter:
    def __init__(self, base_url: str | None, send: Send) -> None:
        self.base_url = base_url.rstrip("/") if base_url else None
        self.send = send

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    def ensure_configured(self) -> None:
        if not self.configured:
            raise ContractUnavailable("LumiSeal is not configured yet (LUMISEAL_BASE_URL is empty).")

    def _post(self, path: str, session: dict, messages: list[dict]) -> dict:
        self.ensure_configured()
        try:
            body = self.send("POST", f"{self.base_url}{path}", body={"session": session, "messages": messages})
        except UpstreamError as exc:
            if exc.status is None or exc.status >= 500:
                raise ServiceError(503, "LumiSeal cannot be reached right now.") from None
            raise ServiceError(502, f"LumiSeal rejected the request (HTTP {exc.status}).") from None
        if not isinstance(body, dict):
            raise ServiceError(502, "LumiSeal returned an unexpected response.")
        return body

    def reply(self, session: dict, messages: list[dict]) -> StudentReply:
        """Lumi's next question for the transcript so far (an opening question when empty)."""
        body = self._post("/student/reply", session, messages)
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ServiceError(502, "LumiSeal returned a reply without text.")
        reply_type = body.get("replyType")
        return StudentReply(text.strip(), reply_type if reply_type in REPLY_TYPES else None)

    def evaluate(self, session: dict, messages: list[dict]) -> Assessment:
        """LumiSeal's assessment of the participant's explanations."""
        body = self._post("/assessment/evaluate", session, messages)
        overall = _score(body.get("overall"))
        if overall is None:
            raise ServiceError(502, "LumiSeal returned an assessment without a valid overall score.")
        return Assessment(
            overall=overall, conceptual_accuracy=_score(body.get("conceptualAccuracy")),
            completeness=_score(body.get("completeness")), clarity=_score(body.get("clarity")),
            use_of_examples=_score(body.get("useOfExamples")), misconceptions=_texts(body.get("misconceptions")),
            concepts_to_improve=_texts(body.get("conceptsToImprove")), recommendations=_texts(body.get("recommendations")),
        )

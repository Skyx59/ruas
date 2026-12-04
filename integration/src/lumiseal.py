"""LumiSeal adapter. The only place that knows LumiSeal's API.

Kontrak LumiSeal belum pasti: tidak ada dokumentasi publik, dan belum ada kesepakatan tentang
path, autentikasi, body, status sesi, maupun tanda tangan webhook. Setiap bagian yang
bergantung pada kontrak ditandai TODO(LumiSeal) dan menjawab 503 CONTRACT_UNAVAILABLE. Bagian
ini tidak diisi tebakan. Layanan lain (validasi pengguna, penyimpanan sesi, penerusan hasil ke
core) sudah berjalan dan cukup memanggil metode di bawah.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal

from .errors import ContractUnavailable
from .http import Send

SessionStatus = Literal["pending", "completed", "cancelled"]


@dataclass(frozen=True)
class LumiSealSession:
    id: str
    url: str
    """Link the participant opens to take the session."""


@dataclass(frozen=True)
class SessionResult:
    session_id: str
    status: SessionStatus
    score: float | None = None
    """0-100, required when completed."""
    misconceptions: tuple[str, ...] = field(default_factory=tuple)
    """Concept codes the participant misunderstood. RUAS key concepts: incident_type, severity."""


class LumiSealAdapter:
    def __init__(self, base_url: str | None, api_key: str | None, send: Send) -> None:
        self.base_url = base_url
        self.api_key = api_key
        self.send = send

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.api_key)

    def ensure_configured(self) -> None:
        if not self.configured:
            raise ContractUnavailable(
                "LumiSeal is not configured yet (LUMISEAL_BASE_URL and LUMISEAL_API_KEY are empty)."
            )

    @staticmethod
    def _contract_pending(what: str) -> ContractUnavailable:
        return ContractUnavailable(
            f"The LumiSeal contract to {what} is not confirmed yet; see integration/README.md."
        )

    def create_session(self, *, reference: str, guide_version: str, guide_pdf_url: str,
                       callback_url: str | None) -> LumiSealSession:
        """Start a session for one participant on the given guide PDF."""
        self.ensure_configured()
        # TODO(LumiSeal): method dan path pembuatan sesi; cara mengirim LUMISEAL_API_KEY (header
        # apa, dengan atau tanpa awalan); nama field untuk referensi peserta (`reference` = ID
        # pengguna RUAS, tanpa email atau nama), URL PDF panduan, versi panduan, dan URL webhook;
        # serta field respons untuk ID sesi dan tautan sesi. Panggil lewat self.send(...).
        raise self._contract_pending("create a session")

    def get_session(self, session_id: str) -> SessionResult:
        """Current status of a session (fallback when the webhook does not arrive)."""
        self.ensure_configured()
        # TODO(LumiSeal): method dan path status sesi; daftar status LumiSeal dan pemetaannya ke
        # pending/completed/cancelled; field skor (skala 0-100?) dan daftar miskonsepsi beserta
        # kode konsepnya (perlu dipetakan ke incident_type dan severity).
        raise self._contract_pending("read a session")

    def verify_webhook(self, body: bytes, headers: Mapping[str, str]) -> bool:
        """True when the webhook was signed by LumiSeal."""
        self.ensure_configured()
        # TODO(LumiSeal): nama header tanda tangan, algoritma (mis. HMAC-SHA256), apa yang
        # ditandatangani (body mentah, dengan atau tanpa timestamp), dan secret yang dipakai.
        # Bila secret terpisah dari API key, tambahkan LUMISEAL_WEBHOOK_SECRET ke settings dan
        # .env.example. Bandingkan dengan hmac.compare_digest.
        raise self._contract_pending("verify webhook signatures")

    def parse_webhook(self, body: bytes) -> SessionResult:
        """The session result carried by a verified webhook."""
        self.ensure_configured()
        # TODO(LumiSeal): bentuk body webhook (jenis event, ID sesi, status, skor, miskonsepsi)
        # dan pemetaannya ke SessionResult, sama dengan get_session.
        raise self._contract_pending("read webhook results")

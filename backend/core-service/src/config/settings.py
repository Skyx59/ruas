import os
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class Settings(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    db_path: Path = Path("data/ruas.sqlite3")
    photo_dir: Path | None = None
    """Direktori foto laporan (volume Docker terpisah). Bawaan: `photos/` di samping database."""
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    jwt_secret: SecretStr
    # Panduan sertifikasi pelapor (PDF untuk LumiSeal). Kosong = belum dikonfigurasi.
    certification_guide_version: str | None = Field(default=None, min_length=1, max_length=50)
    certification_guide_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://\S+$")
    # Sumber data lingkungan publik (tanpa key).
    open_meteo_base_url: str = Field(default="https://api.open-meteo.com/v1/forecast", pattern=r"^https?://\S+$")
    petabencana_base_url: str = Field(default="https://data.petabencana.id", pattern=r"^https?://\S+$")
    ors_api_key: SecretStr | None = None
    ors_base_url: str = Field(default="https://api.heigit.org/openrouteservice", pattern=r"^https?://\S+$")
    ors_geocode_base_url: str = Field(default="https://api.heigit.org/pelias/v1", pattern=r"^https?://\S+$")
    payment_webhook_secret: SecretStr | None = None
    """HMAC secret of the payment webhook. Empty = payments not configured (503)."""
    external_sources_enabled: bool = True
    """False makes every external source behave as unreachable (used by tests)."""

    @field_validator("jwt_secret")
    @classmethod
    def validate_secret(cls, secret: SecretStr) -> SecretStr:
        value = secret.get_secret_value()
        if not re.fullmatch(r"[0-9a-f]{64}", value) or len(set(value)) < 8:
            raise ValueError("RUAS_JWT_SECRET must be a random 32-byte key encoded as lowercase hex.")
        return secret

    @field_validator("payment_webhook_secret")
    @classmethod
    def validate_webhook_secret(cls, secret: SecretStr | None) -> SecretStr | None:
        if secret is not None and len(secret.get_secret_value()) < 32:
            raise ValueError("PAYMENT_WEBHOOK_SECRET must be at least 32 random characters.")
        return secret

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            db_path=Path(os.environ.get("RUAS_DB_PATH", "data/ruas.sqlite3")),
            photo_dir=Path(os.environ["RUAS_PHOTO_DIR"]) if os.environ.get("RUAS_PHOTO_DIR") else None,
            log_level=os.environ.get("RUAS_LOG_LEVEL", "INFO").upper(),
            jwt_secret=SecretStr(os.environ.get("RUAS_JWT_SECRET", "")),
            certification_guide_version=os.environ.get("RUAS_CERTIFICATION_GUIDE_VERSION") or None,
            certification_guide_url=os.environ.get("RUAS_CERTIFICATION_GUIDE_URL") or None,
            open_meteo_base_url=os.environ.get("OPEN_METEO_BASE_URL") or "https://api.open-meteo.com/v1/forecast",
            petabencana_base_url=os.environ.get("PETABENCANA_BASE_URL") or "https://data.petabencana.id",
            ors_api_key=SecretStr(os.environ["ORS_API_KEY"]) if os.environ.get("ORS_API_KEY") else None,
            ors_base_url=os.environ.get("ORS_BASE_URL") or "https://api.heigit.org/openrouteservice",
            ors_geocode_base_url=os.environ.get("ORS_GEOCODE_BASE_URL") or "https://api.heigit.org/pelias/v1",
            payment_webhook_secret=(
                SecretStr(os.environ["PAYMENT_WEBHOOK_SECRET"]) if os.environ.get("PAYMENT_WEBHOOK_SECRET") else None
            ),
        )

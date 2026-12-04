import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from .constants import DEFAULT_CORE_BASE_URL

URL_PATTERN = r"^https?://\S+$"


class Settings(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    db_path: Path = Path("data/integration.sqlite3")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    core_base_url: str = Field(default=DEFAULT_CORE_BASE_URL, pattern=URL_PATTERN)
    core_api_key: SecretStr | None = None
    """API key jenis integrasi dari core (cakupan certifications:write)."""
    public_base_url: str | None = Field(default=None, pattern=URL_PATTERN)
    """URL publik layanan ini, untuk alamat webhook yang diberikan ke LumiSeal."""
    lumiseal_base_url: str | None = Field(default=None, pattern=URL_PATTERN)
    lumiseal_api_key: SecretStr | None = None
    outbound_enabled: bool = True
    """False makes every upstream behave as unreachable (used by tests)."""

    @classmethod
    def from_environment(cls) -> "Settings":
        def secret(name: str) -> SecretStr | None:
            return SecretStr(os.environ[name]) if os.environ.get(name) else None

        return cls(
            db_path=Path(os.environ.get("INTEGRATION_DB_PATH", "data/integration.sqlite3")),
            log_level=os.environ.get("INTEGRATION_LOG_LEVEL", "INFO").upper(),
            core_base_url=(os.environ.get("RUAS_CORE_BASE_URL") or DEFAULT_CORE_BASE_URL).rstrip("/"),
            core_api_key=secret("RUAS_INTEGRATION_API_KEY"),
            public_base_url=(os.environ.get("INTEGRATION_PUBLIC_URL") or "").rstrip("/") or None,
            lumiseal_base_url=(os.environ.get("LUMISEAL_BASE_URL") or "").rstrip("/") or None,
            lumiseal_api_key=secret("LUMISEAL_API_KEY"),
        )

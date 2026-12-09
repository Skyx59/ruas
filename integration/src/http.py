import json
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .constants import HTTP_TIMEOUT_SECONDS, USER_AGENT

Send = Callable[..., Any]


class UpstreamError(Exception):
    """An upstream service could not be reached or answered with an error."""

    def __init__(self, message: str, status: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body

    def error_message(self) -> str | None:
        """Message of an RUAS-style error body ({"error": {"message": ...}}), if any."""
        if isinstance(self.body, dict) and isinstance(self.body.get("error"), dict):
            message = self.body["error"].get("message")
            return message if isinstance(message, str) else None
        return None

    def error_code(self) -> str | None:
        if isinstance(self.body, dict) and isinstance(self.body.get("error"), dict):
            return self.body["error"].get("code")
        return None


def send_json(method: str, url: str, *, params: dict[str, Any] | None = None, body: Any = None,
              headers: dict[str, str] | None = None, timeout: float = HTTP_TIMEOUT_SECONDS) -> Any:
    """One JSON request with the standard library."""
    full_url = f"{url}?{urlencode(params)}" if params else url
    data = json.dumps(body).encode() if body is not None else None
    request = Request(full_url, data=data, method=method, headers={
        "User-Agent": USER_AGENT, "Accept": "application/json",
        **({"Content-Type": "application/json"} if data is not None else {}), **(headers or {}),
    })
    try:
        with urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read())
        except (ValueError, OSError):
            detail = None
        raise UpstreamError(f"HTTP {exc.code}", status=exc.code, body=detail) from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise UpstreamError(type(exc).__name__) from exc


def disabled_send(method: str, url: str, **kwargs: Any) -> Any:
    """Used when outbound requests are turned off (tests): behaves like an unreachable service."""
    raise UpstreamError("outbound requests disabled")

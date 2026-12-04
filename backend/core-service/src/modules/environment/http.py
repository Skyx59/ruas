import json
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .constants import EXTERNAL_TIMEOUT_SECONDS, USER_AGENT

Fetch = Callable[[str, dict[str, Any]], Any]
Send = Callable[..., Any]


class SourceError(Exception):
    """An external source could not be reached or answered with unusable data."""

    def __init__(self, message: str, status: int | None = None, body: Any = None) -> None:
        super().__init__(message)
        self.status = status
        self.body = body


def send_json(method: str, url: str, *, params: dict[str, Any] | None = None, body: Any = None,
              headers: dict[str, str] | None = None) -> Any:
    """One JSON request with the standard library (no extra dependency on the STB)."""
    full_url = f"{url}?{urlencode(params)}" if params else url
    data = json.dumps(body).encode() if body is not None else None
    request = Request(full_url, data=data, method=method, headers={
        "User-Agent": USER_AGENT, "Accept": "application/json, application/geo+json",
        **({"Content-Type": "application/json"} if data is not None else {}), **(headers or {}),
    })
    try:
        with urlopen(request, timeout=EXTERNAL_TIMEOUT_SECONDS) as response:
            return json.loads(response.read())
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read())
        except (ValueError, OSError):
            detail = None
        raise SourceError(f"HTTP {exc.code}", status=exc.code, body=detail) from exc
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        raise SourceError(type(exc).__name__) from exc


def fetch_json(url: str, params: dict[str, Any]) -> Any:
    return send_json("GET", url, params=params)


def disabled_fetch(url: str, params: dict[str, Any]) -> Any:
    """Used when outbound requests are turned off (tests): behaves like an unreachable source."""
    raise SourceError("external sources disabled")


def disabled_send(method: str, url: str, **kwargs: Any) -> Any:
    raise SourceError("external sources disabled")

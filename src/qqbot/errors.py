"""Stable, catchable exceptions. No exception holds a request or its headers."""

from __future__ import annotations

from typing import Any


class QQError(Exception):
    """Base class for errors raised by the SDK."""


class TransportError(QQError):
    """The request failed before QQ returned a usable HTTP response."""


class ProtocolError(QQError):
    """The peer returned an invalid or incomplete payload."""


class APIError(QQError):
    """A QQ API rejected the request. Branch on code, not translated text."""

    def __init__(
        self,
        message: str,
        *,
        status: int,
        code: int | str | None = None,
        trace_id: str | None = None,
        data: Any = None,
        retry_after: float | None = None,
    ) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.trace_id = trace_id
        self.data = data
        self.retry_after = retry_after
        detail = f"HTTP {status}"
        if code is not None:
            detail += f", code={code}"
        if trace_id:
            detail += f", trace_id={trace_id}"
        super().__init__(f"{message} ({detail})")

    @property
    def is_server_error(self) -> bool:
        """Whether QQ explicitly permits a bounded backoff retry for this code."""
        return isinstance(self.code, int) and 50_000_000 <= self.code < 60_000_000


class AuthenticationError(APIError):
    """Invalid application credentials or expired authorization."""


class RateLimitError(APIError):
    """A rate limit was reached. Inspect retry_after and the business code."""


class GatewayError(QQError):
    """A non-recoverable gateway failure, or an exhausted reconnect budget."""

    def __init__(self, message: str, *, code: int | None = None) -> None:
        self.code = code
        super().__init__(message if code is None else f"{message} (close={code})")


class UploadError(QQError):
    """File changed, metadata was invalid, or the storage service rejected a part."""


class RegistrationError(QQError):
    """Malformed QR binding data or a failed credential integrity check."""


class RegistrationExpired(RegistrationError):
    """The QQ binding task expired. Start a new task."""

"""Single-loop, lazy HTTP transport shared by all OpenAPI resources."""

from __future__ import annotations

import asyncio
import json
import math
import random
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Self
from urllib.parse import quote

import aiohttp
from yarl import URL

from .errors import (
    APIError,
    AuthenticationError,
    ProtocolError,
    RateLimitError,
    TransportError,
)

API_BASE = "https://api.bot.qq.com"
TOKEN_PATH = "/app/getAppAccessToken"
Object = dict[str, Any]
Payload = Mapping[str, Any]
Result = Object | list[Object]


@dataclass(frozen=True, slots=True)
class Credentials:
    """Bot application credentials. Keep the secret on the server."""

    app_id: str
    secret: str = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.app_id, str) or not self.app_id.strip():
            raise ValueError("app_id must be a non-empty string")
        if any(c in self.app_id for c in "\r\n"):
            raise ValueError("Invalid app_id")
        if not isinstance(self.secret, str) or not self.secret.strip():
            raise ValueError("secret must be a non-empty string")


@dataclass(frozen=True, slots=True)
class _Token:
    value: str = field(repr=False)
    refresh_at: float


def compact(values: Payload) -> Object:
    """Omit unset parameters while preserving 0, false, empty strings and lists."""
    return {k: v for k, v in values.items() if v is not None}


def segment(value: str) -> str:
    """Quote an opaque OpenID / message ID exactly once as one path segment."""
    if not isinstance(value, str) or not value.strip() or value in {".", ".."}:
        raise ValueError("Expected a non-empty string ID")
    return quote(value, safe="")


def endpoint(value: str) -> str:
    url = URL(value)
    if (
        not url.host
        or url.user is not None
        or url.query_string
        or url.fragment
        or (
            url.scheme != "https"
            and not (url.scheme == "http" and url.host in {"127.0.0.1", "localhost", "::1"})
        )
    ):
        raise ValueError("Expected an HTTPS endpoint (HTTP is allowed on loopback only)")
    return str(url).rstrip("/")


def _parse_numeric_field(value: Any) -> int | str | None:
    if value is None:
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and value.isdecimal() and len(value) <= 16:
        return int(value)
    return str(value)


def _retry_after(value: str | None) -> float | None:
    if value:
        try:
            seconds = float(value)
        except ValueError:
            return None
        if math.isfinite(seconds) and seconds >= 0:
            return seconds
    return None


def _redact(value: str, sensitive: tuple[str, ...]) -> str:
    """Keep upstream echoes of credentials out of exception strings and logs."""
    for item in sensitive:
        if item:
            value = value.replace(item, "[redacted]")
    return value


async def decode_response(
    response: aiohttp.ClientResponse,
    *,
    auth: bool = False,
    binding: bool = False,
    sensitive: tuple[str, ...] = (),
) -> Result:
    """Decode JSON independent of charset declarations and check QQ's business status."""
    status = response.status
    body = await response.read()
    ok = 200 <= status < 300
    data: Any = {}
    if body.strip():
        try:
            data = json.loads(body)
        except (UnicodeDecodeError, ValueError, RecursionError):
            if ok:
                raise ProtocolError(f"Malformed JSON in HTTP {status} response") from None
    obj = data if isinstance(data, dict) else {}
    code = _parse_numeric_field(
        obj.get("err_code", obj.get("code", obj.get("retcode") if binding else None))
    )
    # QQ uses a successful HTTP status with a non-zero code for pending content audits.
    if ok and code in (304023, 304024) and not (auth or binding):
        return obj
    if not ok or code not in (None, 0):
        cls: type[APIError] = APIError
        if status == 429 or code in (100001, 40034100, 40034145, 40034146):
            cls = RateLimitError
        elif auth or status == 401 or code == 40011027:
            cls = AuthenticationError
        message = obj.get("message") or obj.get("msg") or response.reason or "QQ API error"
        trace = obj.get("trace_id") or response.headers.get("X-Tps-trace-ID")
        raise cls(
            _redact(str(message), sensitive),
            status=status,
            code=_redact(code, sensitive) if isinstance(code, str) else code,
            trace_id=_redact(str(trace), sensitive) if trace else None,
            data=None if auth or binding else obj.get("data"),
            retry_after=_retry_after(response.headers.get("Retry-After")),
        )
    if isinstance(data, dict) or (
        isinstance(data, list) and all(isinstance(item, dict) for item in data)
    ):
        return data
    raise ProtocolError("Expected a JSON object or a list of objects")


class Session:
    """Close only sessions created by the SDK. Never reopen after shutdown."""

    def __init__(self, session: aiohttp.ClientSession | None, timeout: float) -> None:
        if timeout <= 0 or not math.isfinite(timeout):
            raise ValueError("timeout must be finite and positive")
        self._session = session
        self._owns_session = session is None
        self._closed = False
        self.timeout = aiohttp.ClientTimeout(total=timeout)

    @property
    def closed(self) -> bool:
        return self._closed or (self._session is not None and self._session.closed)

    @property
    def session(self) -> aiohttp.ClientSession:
        if self.closed:
            raise RuntimeError("This client is closed")
        if self._session is None:
            self._session = aiohttp.ClientSession(
                timeout=self.timeout, cookie_jar=aiohttp.DummyCookieJar()
            )
        return self._session

    async def __aenter__(self) -> Self:
        if self.closed:
            raise RuntimeError("This client is closed")
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        self._closed = True
        if self._owns_session and self._session is not None:
            await self._session.close()


def _form(body: Payload, image: bytes) -> aiohttp.FormData:
    form = aiohttp.FormData()
    for key, value in body.items():
        text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        form.add_field(key, text)
    form.add_field(
        "file_image", image, filename="image", content_type="application/octet-stream"
    )
    return form


class HTTP(Session):
    def __init__(
        self,
        credentials: Credentials,
        *,
        base_url: str,
        token_url: str | None,
        session: aiohttp.ClientSession | None,
        timeout: float,
        max_retries: int,
    ) -> None:
        super().__init__(session, timeout)
        if type(max_retries) is not int or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        self.credentials = credentials
        self.base = endpoint(base_url)
        self.token_url = endpoint(token_url) if token_url else self.base + TOKEN_PATH
        self.max_retries = max_retries
        self._token: _Token | None = None
        self._lock = asyncio.Lock()

    async def token(self) -> str:
        """Coalesce simultaneous refreshes. A failed or cancelled load never poisons the cache."""
        if self.closed:
            raise RuntimeError("This client is closed")
        async with self._lock:
            if self.closed:
                raise RuntimeError("This client is closed")
            if self._token and time.monotonic() < self._token.refresh_at:
                return self._token.value
            start = time.monotonic()
            try:
                async with self.session.post(
                    self.token_url,
                    json={
                        "appId": self.credentials.app_id,
                        "clientSecret": self.credentials.secret,
                    },
                    timeout=self.timeout,
                    allow_redirects=False,
                ) as response:
                    result = await decode_response(
                        response, auth=True, sensitive=(self.credentials.secret,)
                    )
            except (aiohttp.ClientError, TimeoutError) as exc:
                raise TransportError("Could not obtain QQ access token") from exc
            if self.closed:
                raise RuntimeError("This client is closed")
            if not isinstance(result, dict):
                raise ProtocolError("Expected a token object")
            value = result.get("access_token")
            ttl = _parse_numeric_field(result.get("expires_in"))
            if not isinstance(ttl, int) or not 0 < ttl < 2**63:
                raise ProtocolError("Missing or invalid expires_in")
            if (
                not isinstance(value, str)
                or not value
                or not value.isprintable()
                or " " in value
            ):
                raise ProtocolError("Invalid access_token or expiry")
            self._token = _Token(value, start + ttl - min(55.0, ttl / 10))
            return value

    def invalidate(self, rejected: str) -> None:
        if self._token and self._token.value == rejected:
            self._token = None

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Payload | None = None,
        json: Payload | None = None,
        file_image: bytes | None = None,
    ) -> Result:
        if (
            not path.startswith("/")
            or path.startswith("//")
            or any(c in "?#\\" or ord(c) < 32 or ord(c) == 127 for c in path)
        ):
            raise ValueError(
                "Pass a relative API path starting with / and use params for queries"
            )
        # Resource IDs are already quoted by segment(). Preserve those escapes
        # while allowing literal spaces and Unicode in extension API paths.
        encoded_path = quote(path, safe="/%:@!$&'()*+,;=")
        url = URL(self.base + encoded_path, encoded=True)
        if any(part in {".", ".."} for part in url.parts):
            raise ValueError("Invalid path segment")
        method = method.upper()
        body = dict(json) if json is not None else None
        query = {
            key: str(value).lower() if isinstance(value, bool) else value
            for key, value in compact(params or {}).items()
        }
        # Only reads and replies carrying an explicit de-duplication key are safe to replay.
        retry_safe = method == "GET" or bool(
            body and body.get("msg_id") and body.get("msg_seq") is not None
        )
        refreshed = False
        attempts = 0
        while True:
            token = await self.token()
            try:
                async with self.session.request(
                    method,
                    url,
                    params=query,
                    headers={
                        "Authorization": f"QQBot {token}",
                        "X-Union-Appid": self.credentials.app_id,
                        "Accept": "application/json",
                    },
                    json=body if file_image is None else None,
                    data=_form(body or {}, file_image) if file_image is not None else None,
                    timeout=self.timeout,
                    allow_redirects=False,
                ) as response:
                    return await decode_response(
                        response, sensitive=(token, self.credentials.secret)
                    )
            except APIError as exc:
                if exc.code == 40011027 and not refreshed:
                    self.invalidate(token)
                    refreshed = True
                    continue
                if not retry_safe or not exc.is_server_error or attempts >= self.max_retries:
                    raise
                await asyncio.sleep(min(30.0, 2.0 ** min(attempts, 5)) + random.random())
                attempts += 1
            except (aiohttp.ClientError, TimeoutError) as exc:
                raise TransportError(f"QQ {method} request failed") from exc

    async def object(
        self,
        method: str,
        path: str,
        *,
        params: Payload | None = None,
        json: Payload | None = None,
        file_image: bytes | None = None,
    ) -> Object:
        # Only the named resource methods use None to represent an omitted
        # argument. An explicit null in Client.request must reach the server.
        body = compact(json) if json is not None else None
        data = await self.request(method, path, params=params, json=body, file_image=file_image)
        if not isinstance(data, dict):
            raise ProtocolError("Expected a JSON object")
        return data

    async def array(
        self, path: str, *, key: str, params: Payload | None = None
    ) -> list[Object]:
        data = await self.request("GET", path, params=params)
        # QQ's guild APIs document both a bare array and a named array.
        items = data.get(key) if isinstance(data, dict) else data
        if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
            raise ProtocolError(f"Expected an array of {key}")
        return items

    async def close(self) -> None:
        self._token = None
        await super().close()

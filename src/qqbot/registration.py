"""QR creation / binding for QQ bots. No app credentials are needed to start."""

from __future__ import annotations

import asyncio
import base64
import binascii
import math
import secrets
from dataclasses import dataclass, field
from enum import IntEnum
from urllib.parse import quote

import aiohttp
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ._http import Credentials, Object, Payload, Session, decode_response, endpoint
from .errors import RegistrationError, RegistrationExpired, TransportError

DEFAULT_BIND_BASE = "https://q.qq.com"


class BindStatus(IntEnum):
    NONE = 0
    PENDING = 1
    COMPLETED = 2
    EXPIRED = 3


@dataclass(frozen=True, slots=True)
class BindTask:
    """Store task_id and bind_key together on the server. Only display qr_url."""

    task_id: str = field(repr=False)
    bind_key: str = field(repr=False)
    qr_url: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if not self.task_id.strip() or not self.bind_key.strip():
            raise ValueError("task_id and bind_key are required")


@dataclass(frozen=True, slots=True)
class BoundBot(Credentials):
    user_openid: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class BindResult:
    status: BindStatus
    credentials: BoundBot | None = None


def generate_bind_key() -> str:
    """Generate a new per-task base64 AES-256 key."""
    return base64.b64encode(secrets.token_bytes(32)).decode("ascii")


def decrypt_secret(encrypted_secret: str, bind_key: str) -> str:
    """Verify QQ's GCM tag before returning UTF-8 credentials."""
    try:
        key = base64.b64decode(bind_key, validate=True)
        envelope = base64.b64decode(encrypted_secret, validate=True)
        if len(key) != 32 or len(envelope) <= 12 + 16:
            raise ValueError
        plaintext = AESGCM(key).decrypt(envelope[:12], envelope[12:], None)
        secret = plaintext.decode("utf-8")
        if not secret.strip():
            raise ValueError
        return secret
    except (binascii.Error, ValueError, TypeError, InvalidTag):
        raise RegistrationError("Could not authenticate QQ binding credentials") from None


def parse_bind_result(data: Payload, bind_key: str) -> BindResult:
    """Decode the data object from /lite/poll_bind_result, including numeric AppIDs."""
    raw_status = data.get("status", 0)
    if isinstance(raw_status, bool) or not isinstance(raw_status, (str, int)):
        raise RegistrationError("Invalid binding status")
    try:
        status = BindStatus(int(raw_status))
    except ValueError:
        raise RegistrationError("Unknown binding status") from None
    if status != BindStatus.COMPLETED:
        return BindResult(status)
    app_id = data.get("bot_appid")
    encrypted = data.get("bot_encrypt_secret")
    if (
        not isinstance(app_id, (str, int))
        or isinstance(app_id, bool)
        or not str(app_id).strip()
        or not isinstance(encrypted, str)
    ):
        raise RegistrationError("Binding completed without credentials")
    user = data.get("user_openid")
    credentials = BoundBot(
        str(app_id).strip(),
        decrypt_secret(encrypted.strip(), bind_key),
        user if isinstance(user, str) else None,
    )
    return BindResult(status, credentials)


class BotRegistration(Session):
    """Async QR binding client for dashboards and standalone programs."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BIND_BASE,
        session: aiohttp.ClientSession | None = None,
        timeout: float = 10,
        interval: float = 2,
    ) -> None:
        super().__init__(session, timeout)
        if interval <= 0 or not math.isfinite(interval):
            raise ValueError("interval must be finite and positive")
        self.base_url = endpoint(base_url)
        self.interval = interval

    async def _post(self, path: str, payload: Payload) -> Object:
        try:
            async with self.session.post(
                self.base_url + path,
                json=payload,
                headers={"Accept": "application/json"},
                timeout=self.timeout,
                allow_redirects=False,
            ) as response:
                result = await decode_response(
                    response,
                    binding=True,
                    sensitive=tuple(
                        value for value in payload.values() if isinstance(value, str)
                    ),
                )
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise TransportError("QQ QR registration request failed") from exc
        if not isinstance(result, dict) or not isinstance(result.get("data"), dict):
            raise RegistrationError("QQ registration response missing data")
        data: Object = result["data"]
        return data

    async def create(self, *, source: str | None = None) -> BindTask:
        """Start a fresh task. Pass an approved partner source if applicable."""
        key = generate_bind_key()
        data = await self._post("/lite/create_bind_task", {"key": key})
        task_id = data.get("task_id")
        if not isinstance(task_id, str) or not task_id.strip():
            raise RegistrationError("QQ registration response missing task_id")
        task_id = task_id.strip()
        query = f"task_id={quote(task_id, safe='')}"
        if source:
            query += f"&source={quote(source, safe='')}"
        url = f"{self.base_url}/qqbot/openclaw/connect.html?{query}&_wv=2"
        return BindTask(task_id, key, url)

    async def poll(self, task: BindTask) -> BindResult:
        """Poll once. Dashboards can resume polling with BindTask(task_id, bind_key)."""
        data = await self._post("/lite/poll_bind_result", {"task_id": task.task_id})
        return parse_bind_result(data, task.bind_key)

    async def wait(self, task: BindTask, *, timeout: float = 180) -> BoundBot:
        """Wait for binding. Raises TimeoutError or RegistrationExpired without auto-renewal."""
        if timeout <= 0 or not math.isfinite(timeout):
            raise ValueError("timeout must be finite and positive")
        async with asyncio.timeout(timeout):
            while True:
                result = await self.poll(task)
                if result.credentials is not None:
                    return result.credentials
                if result.status == BindStatus.EXPIRED:
                    raise RegistrationExpired("QQ binding task has expired")
                await asyncio.sleep(self.interval)

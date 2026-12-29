"""Signed QQ HTTP callbacks, framework-neutral at the byte boundary."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from aiohttp import web
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from ._http import Object
from .errors import ProtocolError
from .events import Event, Message, parse_event

if TYPE_CHECKING:
    from .client import Client


logger = logging.getLogger(__name__)
_TIMESTAMP = re.compile(r"[0-9]{1,16}")
_SIGNATURE = re.compile(r"[0-9a-fA-F]{128}")
_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{1,128}")
_Key = tuple[str, ...]


def _private_key(secret: str) -> Ed25519PrivateKey:
    if not secret:
        raise ValueError("The bot secret cannot be empty")
    seed = secret.encode("utf-8")
    while len(seed) < 32:
        seed *= 2
    return Ed25519PrivateKey.from_private_bytes(seed[:32])


def _verify(public_key: Ed25519PublicKey, timestamp: str, signature: str, body: bytes) -> bool:
    if not _TIMESTAMP.fullmatch(timestamp) or not _SIGNATURE.fullmatch(signature):
        return False
    try:
        public_key.verify(bytes.fromhex(signature), timestamp.encode("ascii") + body)
    except (ValueError, InvalidSignature):
        return False
    return True


def verify_signature(secret: str, timestamp: str, signature: str, body: bytes) -> bool:
    """Verify the exact bytes. Webhook.handle also checks freshness and application ID."""
    return _verify(_private_key(secret).public_key(), timestamp, signature, body)


@dataclass(frozen=True, slots=True)
class WebhookResponse:
    status: int
    body: Object


def _ack(success: bool) -> WebhookResponse:
    return WebhookResponse(200, {"op": 12, "d": 0 if success else 1})


def _error(status: int, message: str) -> WebhookResponse:
    return WebhookResponse(status, {"error": message})


def _delivery_key(event: Event) -> _Key | None:
    if isinstance(event, Message) and event.id:
        # An identical QQ message can be re-enveloped with a new event ID.
        return (
            "message",
            event.name,
            event.group_openid or event.channel_id or event.sender_id,
            event.id,
            event.scene_value("msg_idx") or str(event.raw_data.get("msg_seq", "")),
        )
    if event.event_id:
        return ("event", event.event_id)
    return None


class Webhook:
    """Instantiate once per bot so duplicate deliveries share a bounded cache.

    Processing is acknowledged only after handlers complete. Slow applications
    should persist or enqueue the event in a handler and process it separately.
    """

    def __init__(
        self,
        client: Client,
        *,
        max_age: float | None = 300,
        dedup_ttl: float = 300,
        capacity: int = 4096,
        max_body_size: int = 2 * 1024**2,
        max_inflight: int = 128,
    ) -> None:
        if max_age is not None and (max_age < 0 or not math.isfinite(max_age)):
            raise ValueError("Invalid signature age")
        if (
            not math.isfinite(dedup_ttl)
            or dedup_ttl < 0
            or min(capacity, max_body_size, max_inflight) < 1
        ):
            raise ValueError("Invalid webhook limits")
        self._client = client
        self._key = _private_key(client._http.credentials.secret)
        self._public_key = self._key.public_key()
        self._max_age = max_age
        self._ttl = dedup_ttl
        self._capacity = capacity
        self.max_body_size = max_body_size
        self._max_inflight = max_inflight
        self._seen: OrderedDict[_Key, float] = OrderedDict()
        self._pending: dict[_Key, asyncio.Future[bool]] = {}
        self._inflight = 0

    def _challenge(self, data: object) -> WebhookResponse:
        if not isinstance(data, dict):
            return _error(400, "Invalid validation payload")
        timestamp = data.get("event_ts")
        token = data.get("plain_token")
        # This is the one unsigned operation. Never sign arbitrary JSON or event bodies.
        if not (
            isinstance(timestamp, str)
            and isinstance(token, str)
            and _TIMESTAMP.fullmatch(timestamp)
            and _CHALLENGE.fullmatch(token)
        ):
            return _error(400, "Invalid validation payload")
        signature = self._key.sign((timestamp + token).encode("ascii")).hex()
        return WebhookResponse(200, {"plain_token": token, "signature": signature})

    async def handle(self, body: bytes, headers: Mapping[str, str]) -> WebhookResponse:
        """Process the unmodified body and case-insensitive HTTP headers."""
        if len(body) > self.max_body_size:
            return _error(413, "Payload too large")
        lower = {k.lower(): v for k, v in headers.items()}
        if lower.get("x-bot-appid", self._client.app_id) != self._client.app_id:
            return _error(403, "Wrong bot")
        timestamp = lower.get("x-signature-timestamp", "")
        signature = lower.get("x-signature-ed25519", "")
        try:
            payload = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return _error(400, "Invalid JSON")
        if not isinstance(payload, dict) or type(payload.get("op")) is not int:
            return _error(400, "Invalid payload")
        op = payload["op"]
        if (
            op == 13
            and "x-signature-ed25519" not in lower
            and "x-signature-timestamp" not in lower
        ):
            return self._challenge(payload.get("d"))
        if not _verify(self._public_key, timestamp, signature, body):
            return _error(401, "Invalid signature")
        if self._max_age is not None and abs(time.time() - int(timestamp)) > self._max_age:
            return _error(401, "Stale signature")
        if op == 13:
            return self._challenge(payload.get("d"))
        if op == 1:
            return WebhookResponse(200, {"op": 11, "d": payload.get("d")})
        if op != 0:
            return _error(400, "Unsupported opcode")
        try:
            event = parse_event(payload, client=self._client)
        except ProtocolError:
            return _error(400, "Invalid event")
        return await self._dispatch(event)

    async def _dispatch(self, event: Event) -> WebhookResponse:
        key = _delivery_key(event)
        now = time.monotonic()
        while self._seen and next(iter(self._seen.values())) <= now:
            self._seen.popitem(last=False)
        if key is not None:
            if key in self._seen:
                return _ack(True)
            if key in self._pending:
                return _ack(await asyncio.shield(self._pending[key]))
        if self._inflight >= self._max_inflight or self._client.closed:
            return _ack(False)
        if key is not None:
            self._pending[key] = asyncio.get_running_loop().create_future()
        self._inflight += 1
        success = False
        try:
            await self._client._deliver(event)
            success = True
            if key is not None and self._ttl:
                self._seen[key] = time.monotonic() + self._ttl
                while len(self._seen) > self._capacity:
                    self._seen.popitem(last=False)
        except Exception:
            logger.exception("QQ webhook handler failed for %s", event.name)
        finally:
            self._inflight -= 1
            if key is not None:
                self._pending.pop(key).set_result(success)
        return _ack(success)

    async def aiohttp_handler(self, request: web.Request) -> web.Response:
        """Use as an aiohttp POST route, e.g. app.router.add_post('/qq', hook.aiohttp_handler)."""
        if request.method != "POST":
            raise web.HTTPMethodNotAllowed(request.method, ["POST"])
        body = bytearray()
        async for part in request.content.iter_chunked(65536):
            if len(body) + len(part) > self.max_body_size:
                return web.json_response({"error": "Payload too large"}, status=413)
            body.extend(part)
        response = await self.handle(bytes(body), request.headers)
        return web.json_response(response.body, status=response.status)

    async def asgi(
        self,
        scope: dict[str, Any],
        receive: Callable[[], Awaitable[dict[str, Any]]],
        send: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> None:
        """Mount as an HTTP-only ASGI route. The parent app owns the bot lifespan."""
        if scope["type"] != "http":
            raise ValueError("Mount webhook.asgi on an HTTP route")
        if scope["method"] != "POST":
            response = _error(405, "POST required")
        else:
            headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope["headers"]}
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > self.max_body_size:
                    response = _error(413, "Payload too large")
                    break
                body.extend(chunk)
                if not message.get("more_body", False):
                    response = await self.handle(bytes(body), headers)
                    break
        data = json.dumps(response.body, separators=(",", ":")).encode()
        await send(
            {
                "type": "http.response.start",
                "status": response.status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(data)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": data})

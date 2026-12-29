"""Real loopback HTTP, multipart and WebSocket transport. No QQ account required."""

from __future__ import annotations

from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer


@dataclass
class Call:
    method: str
    path: str
    headers: dict[str, str]
    query: dict[str, str]
    body: Any
    raw_path: str


class QQServer:
    def __init__(self) -> None:
        app = web.Application(client_max_size=16 * 1024**2)
        app.router.add_route("*", "/{tail:.*}", self.handle)
        self.server = TestServer(app)
        self.calls: list[Call] = []
        self.auth: list[Call] = []
        self.tokens: deque[Any] = deque()
        self.replies: deque[Any] = deque()
        self.websocket: Callable[[web.Request], Awaitable[web.WebSocketResponse]] | None = None

    @property
    def url(self) -> str:
        return str(self.server.make_url("")).rstrip("/")

    @property
    def ws_url(self) -> str:
        return self.url.replace("http://", "ws://") + "/ws"

    async def handle(self, request: web.Request) -> web.StreamResponse:
        if request.path == "/ws" and self.websocket:
            return await self.websocket(request)
        body: Any = None
        if request.content_type == "application/json":
            body = await request.json()
        elif request.content_type == "multipart/form-data":
            body = {}
            reader = await request.multipart()
            async for part in reader:
                body[part.name] = (
                    bytes(await part.read()) if part.filename else await part.text()
                )
        elif request.can_read_body:
            body = await request.read()
        call = Call(
            request.method,
            request.path,
            dict(request.headers),
            dict(request.query),
            body,
            request.raw_path,
        )
        if request.path == "/app/getAppAccessToken":
            self.auth.append(call)
            reply = (
                self.tokens.popleft()
                if self.tokens
                else {"access_token": f"token-{len(self.auth)}", "expires_in": "7200"}
            )
        else:
            self.calls.append(call)
            reply = self.replies.popleft() if self.replies else {}
        if callable(reply):
            reply = await reply(call)
        return reply if isinstance(reply, web.StreamResponse) else web.json_response(reply)


@pytest.fixture
async def qq() -> AsyncIterator[QQServer]:
    peer = QQServer()
    async with peer.server:
        yield peer


@pytest.fixture
async def bot(qq):
    from qqbot import Client

    async with Client("1234", "fake-secret", base_url=qq.url, timeout=2) as client:
        yield client

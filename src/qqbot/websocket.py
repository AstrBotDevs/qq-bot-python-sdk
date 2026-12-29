"""QQ Gateway lifecycle, shard admission, heartbeats and session resumption."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import random
import sys
import time
from collections.abc import AsyncGenerator, Callable, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import aiohttp
from yarl import URL

from ._http import Object, Payload
from .errors import GatewayError, ProtocolError, TransportError
from .events import Event, parse_event
from .intents import EventType, Intents

if TYPE_CHECKING:
    from .client import Client

logger = logging.getLogger(__name__)
_FATAL = {
    4001: "Invalid opcode",
    4002: "Invalid payload",
    4010: "Invalid shard",
    4011: "More shards required",
    4012: "Unsupported version",
    4013: "Invalid intents",
    4014: "Unauthorized intents",
    4914: "Bot unavailable outside the sandbox",
    4915: "Bot disabled",
}
_WINDOW_SECONDS = 5.0


@dataclass(frozen=True, slots=True)
class ReconnectInfo:
    """A pending retry. shard_id is None during gateway discovery."""

    shard_id: int | None
    attempt: int
    delay: float
    code: int | None


@dataclass(frozen=True, slots=True)
class WebSocketOptions:
    """Transport policy. The default discovers and runs all recommended shards."""

    use_gateway_bot: bool = True
    handshake_timeout: float = 25
    max_reconnects: int | None = None
    initial_backoff: float = 1
    max_backoff: float = 60
    queue_size: int = 256
    drain_timeout: float = 10
    on_reconnect: Callable[[ReconnectInfo], None] | None = None

    def __post_init__(self) -> None:
        if self.max_reconnects is not None and self.max_reconnects < 0:
            raise ValueError("max_reconnects must be non-negative or None")
        if self.queue_size < 1:
            raise ValueError("queue_size must be positive")
        times = (
            self.handshake_timeout,
            self.initial_backoff,
            self.max_backoff,
            self.drain_timeout,
        )
        if (
            not all(math.isfinite(t) and t > 0 for t in times)
            or self.max_backoff < self.initial_backoff
        ):
            raise ValueError("Invalid WebSocket timing options")


@dataclass(slots=True)
class _Shard:
    index: int
    count: int
    session_id: str | None = field(default=None, repr=False)
    processed: int | None = None
    received: int | None = None
    auth_failures: int = 0

    def reset(self) -> None:
        self.session_id = self.processed = self.received = None

    @property
    def resumable(self) -> bool:
        return bool(self.session_id) and self.processed is not None


class _IdentifyWindow:
    """QQ allows max_concurrency new sessions per rolling five-second window."""

    def __init__(self, limits: Payload) -> None:
        try:
            self._capacity = int(limits.get("max_concurrency", 1))
            self._remaining = int(limits["remaining"]) if "remaining" in limits else None
            self._total = int(limits.get("total", 0))
            self._reset_at = time.monotonic() + int(limits.get("reset_after", 86400000)) / 1000
        except (TypeError, ValueError, OverflowError):
            raise GatewayError("Invalid session_start_limit") from None
        if self._capacity < 1:
            raise GatewayError("Gateway permits no concurrent sessions")
        self._slots = asyncio.Semaphore(self._capacity)

    @asynccontextmanager
    async def admit(self, *, resume: bool) -> AsyncGenerator[None, None]:
        """Reserve a slot before connecting. Start the window when IDENTIFY is sent."""
        if resume:
            yield
            return
        await self._slots.acquire()
        now = time.monotonic()
        if now >= self._reset_at and self._total > 0:
            self._remaining = self._total
            self._reset_at = now + 86400
        if self._remaining is not None:
            if self._remaining <= 0:
                self._slots.release()
                raise GatewayError("QQ session start quota exhausted")
            self._remaining -= 1
        try:
            yield
        except BaseException:
            # A failed TLS upgrade, token load or HELLO did not create a session.
            self._slots.release()
            if self._remaining is not None:
                self._remaining += 1
            raise
        else:
            asyncio.get_running_loop().call_later(_WINDOW_SECONDS, self._slots.release)


class _Reconnect(Exception):
    def __init__(self, reason: str, code: int | None = None) -> None:
        self.code = code
        super().__init__(reason)


def _gateway_url(value: object, *, local: bool) -> URL:
    if isinstance(value, str):
        try:
            url = URL(value)
            if (
                url.user is None
                and url.host
                and (
                    url.scheme == "wss"
                    or (
                        local
                        and url.scheme == "ws"
                        and url.host in {"127.0.0.1", "localhost", "::1"}
                    )
                )
            ):
                return url
        except (ValueError, UnicodeError):
            pass
    raise GatewayError("Invalid WebSocket gateway URL")


async def _receive(ws: aiohttp.ClientWebSocketResponse) -> Object:
    message = await ws.receive()
    if message.type not in (aiohttp.WSMsgType.TEXT, aiohttp.WSMsgType.BINARY):
        code = message.data if message.type == aiohttp.WSMsgType.CLOSE else ws.close_code
        raise _Reconnect("Socket closed", code)
    try:
        payload = json.loads(message.data)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise _Reconnect("Malformed gateway JSON") from None
    if not isinstance(payload, dict) or type(payload.get("op")) is not int:
        raise _Reconnect("Invalid gateway payload")
    return payload


async def _cancel(tasks: Iterable[asyncio.Task[Any]]) -> None:
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)


class WebSocket:
    """One managed gateway per client. start() runs until stopped or cancelled."""

    def __init__(self, client: Client) -> None:
        self._client = client
        self._stop = asyncio.Event()
        self._done = asyncio.Event()
        self._done.set()
        self._ready = asyncio.Event()
        self._connected: set[int] = set()
        self._workers: set[asyncio.Task[None]] = set()
        self._options = WebSocketOptions()
        self._intents = 0
        self._expected = 0

    @property
    def running(self) -> bool:
        return not self._done.is_set()

    @property
    def ready(self) -> bool:
        return self._ready.is_set()

    async def wait_ready(self) -> None:
        """Wait until all requested shards report READY or RESUMED."""
        await self._ready.wait()

    def stop(self) -> None:
        """Request shutdown, including during discovery, backoff or a callback."""
        self._stop.set()

    async def wait_closed(self) -> None:
        if asyncio.current_task() not in self._workers:
            await self._done.wait()

    async def start(
        self,
        intents: Intents | int = Intents.GROUP_AND_C2C_EVENT,
        *,
        shard: tuple[int, int] | None = None,
        options: WebSocketOptions | None = None,
    ) -> None:
        """Run all recommended shards, or just the specified (index, count)."""
        if self.running:
            raise RuntimeError("WebSocket is already running")
        if self._client.closed:
            raise RuntimeError("This client is closed")
        if shard is not None and not (0 <= shard[0] < shard[1]):
            raise ValueError("Expected 0 <= shard index < shard count")
        if not 0 <= intents < 2**32:
            raise ValueError("Invalid intent mask")
        self._options = options or WebSocketOptions()
        self._intents = int(intents)
        self._done.clear()
        self._stop.clear()
        runner = asyncio.create_task(self._run(shard), name="qqbot-gateway")
        stopper = asyncio.create_task(self._stop.wait(), name="qqbot-stop")
        try:
            done, _ = await asyncio.wait({runner, stopper}, return_when=asyncio.FIRST_COMPLETED)
            if runner in done:
                await runner
        finally:
            self._stop.set()
            try:
                await _cancel((runner, stopper))
            finally:
                self._ready.clear()
                self._connected.clear()
                self._done.set()

    async def _backoff(
        self, attempt: int, *, shard_id: int | None = None, code: int | None = None
    ) -> None:
        options = self._options
        if options.max_reconnects is not None and attempt >= options.max_reconnects:
            raise GatewayError("WebSocket reconnect limit reached", code=code)
        base = min(options.max_backoff, options.initial_backoff * 2 ** min(attempt, 20))
        delay = min(options.max_backoff, base * random.uniform(1, 1.25))
        logger.warning("Reconnecting to QQ in %.2fs (close code %s)", delay, code)
        if options.on_reconnect is not None:
            try:
                options.on_reconnect(ReconnectInfo(shard_id, attempt + 1, delay, code))
            except Exception:
                logger.exception("QQ reconnect observer failed")
        await asyncio.sleep(delay)

    async def _run(self, shard: tuple[int, int] | None) -> None:
        attempt = 0
        while True:
            try:
                if self._options.use_gateway_bot:
                    gateway: Payload = await self._client.gateway.bot()
                else:
                    gateway = await self._client.gateway.get()
                if not gateway.get("url"):
                    raise ProtocolError("Gateway response omitted URL")
                break
            except (TransportError, ProtocolError) as exc:
                if isinstance(exc.__cause__, aiohttp.ClientSSLError):
                    raise GatewayError("Gateway discovery TLS failure") from exc
                if isinstance(exc, ProtocolError) and attempt >= 3:
                    raise
                await self._backoff(attempt)
                attempt += 1
        url = _gateway_url(
            gateway.get("url"), local=self._client._http.base.startswith("http://")
        )
        count = shard[1] if shard else gateway.get("shards", 1)
        limits = gateway.get("session_start_limit", {})
        if type(count) is not int or count < 1 or not isinstance(limits, dict):
            raise GatewayError("Invalid shard discovery response")
        window = _IdentifyWindow(limits)
        indices: Iterable[int] = [shard[0]] if shard else range(count)
        self._expected = 1 if shard else count
        tasks = [
            asyncio.create_task(
                self._maintain(url, _Shard(index, count), window), name=f"qqbot-shard-{index}"
            )
            for index in indices
        ]
        try:
            await asyncio.gather(*tasks)
        finally:
            await _cancel(tasks)

    async def _maintain(self, url: URL, state: _Shard, window: _IdentifyWindow) -> None:
        attempt = 0
        while not self._stop.is_set():
            code = None
            token = None
            started = time.monotonic()
            try:
                async with window.admit(resume=state.resumable):
                    token = await self._client.get_access_token()
                    ws, interval = await self._handshake(url, state, token)
                try:
                    await self._exchange(ws, state, interval)
                finally:
                    await ws.close()
            except _Reconnect as exc:
                code = exc.code
                if code in _FATAL:
                    raise GatewayError(_FATAL[code], code=code) from None
                if code in (4006, 4007) or (code is not None and 4900 <= code <= 4913):
                    state.reset()
                elif code in (9, 4004):
                    if not state.resumable:
                        if state.auth_failures:
                            raise GatewayError(
                                "QQ rejected IDENTIFY twice", code=code
                            ) from None
                        state.auth_failures += 1
                        if token is not None:
                            self._client._http.invalidate(token)
                    state.reset()
                logger.debug("QQ shard %s disconnected: %s", state.index, exc)
            except aiohttp.ClientSSLError as exc:
                raise GatewayError("Gateway TLS failure") from exc
            except aiohttp.WSServerHandshakeError as exc:
                if 400 <= exc.status < 500:
                    raise GatewayError("WebSocket upgrade rejected", code=exc.status) from exc
            except (aiohttp.ClientError, TimeoutError, OSError, TransportError) as exc:
                if isinstance(exc.__cause__, aiohttp.ClientSSLError):
                    raise GatewayError("QQ token TLS failure") from exc
                logger.debug("QQ shard %s transport interrupted", state.index)
            finally:
                self._connected.discard(state.index)
                self._ready.clear()
            if self._stop.is_set():
                return
            if time.monotonic() - started >= 60:
                attempt = 0
            await self._backoff(attempt, shard_id=state.index, code=code)
            attempt += 1

    async def _handshake(
        self, url: URL, state: _Shard, token: str
    ) -> tuple[aiohttp.ClientWebSocketResponse, float]:
        options = self._options
        async with asyncio.timeout(options.handshake_timeout):
            # aiohttp generates its ClientWSTimeout constructor using attrs.
            timeout = aiohttp.ClientWSTimeout(ws_close=2)  # pyright: ignore[reportCallIssue]  # ty: ignore[unknown-argument]
            ws = await self._client._http.session.ws_connect(url, timeout=timeout)
        try:
            async with asyncio.timeout(options.handshake_timeout):
                hello = await _receive(ws)
                try:
                    interval = float(hello["d"]["heartbeat_interval"]) / 1000
                except (KeyError, ValueError, TypeError, OverflowError):
                    raise _Reconnect("Invalid HELLO") from None
                if hello["op"] != 10 or not math.isfinite(interval) or interval <= 0:
                    raise _Reconnect("Invalid HELLO")
                auth = f"QQBot {token}"
                if state.resumable:
                    await ws.send_json(
                        {
                            "op": 6,
                            "d": {
                                "token": auth,
                                "session_id": state.session_id,
                                "seq": state.processed,
                            },
                        }
                    )
                else:
                    await ws.send_json(
                        {
                            "op": 2,
                            "d": {
                                "token": auth,
                                "intents": self._intents,
                                "shard": [state.index, state.count],
                                "properties": {
                                    "$os": sys.platform,
                                    "$browser": "qq-bot-python-sdk",
                                    "$device": "qq-bot-python-sdk",
                                },
                            },
                        }
                    )
            return ws, interval
        except BaseException:
            await ws.close()
            raise

    async def _deliver(self, state: _Shard, queue: asyncio.Queue[Event]) -> None:
        while True:
            event = await queue.get()
            try:
                await self._client._deliver(event)
            except Exception:
                # A broken handler must not tear down the transport or replay forever.
                logger.exception("QQ event handler failed for %s", event.name)
            finally:
                queue.task_done()
            if event.sequence is not None:
                state.processed = event.sequence

    async def _exchange(
        self, ws: aiohttp.ClientWebSocketResponse, state: _Shard, interval: float
    ) -> None:
        options = self._options
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=options.queue_size)
        worker = asyncio.create_task(
            self._deliver(state, queue), name=f"qqbot-events-{state.index}"
        )
        self._workers.add(worker)
        receiver = asyncio.create_task(_receive(ws), name="qqbot-receive")
        state.received = state.processed
        loop = asyncio.get_running_loop()
        next_heartbeat = loop.time() + interval
        login_deadline = loop.time() + options.handshake_timeout
        awaiting_ack = False
        try:
            while True:
                now = loop.time()
                if now >= login_deadline:
                    raise _Reconnect("Timed out waiting for READY")
                if now >= next_heartbeat:
                    if awaiting_ack:
                        raise _Reconnect("Missed heartbeat ACK")
                    await ws.send_json({"op": 1, "d": state.received})
                    awaiting_ack = True
                    next_heartbeat = now + interval
                done, _ = await asyncio.wait(
                    {receiver, worker},
                    timeout=max(0, min(next_heartbeat, login_deadline) - loop.time()),
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if worker in done:
                    await worker
                    raise GatewayError("Event worker stopped")
                if receiver not in done:
                    continue
                payload = receiver.result()
                receiver = asyncio.create_task(_receive(ws), name="qqbot-receive")
                op = payload["op"]
                if op == 11:
                    awaiting_ack = False
                elif op == 1:
                    await ws.send_json({"op": 11, "d": payload.get("d")})
                elif op == 7:
                    raise _Reconnect("Server requested reconnect")
                elif op == 9:
                    raise _Reconnect("Invalid session", 9)
                elif op == 0:
                    try:
                        event = parse_event(payload, client=self._client)
                    except ProtocolError as exc:
                        raise _Reconnect("Invalid dispatch") from exc
                    if event.name == EventType.READY:
                        session_id = event.raw_data.get("session_id")
                        if not isinstance(session_id, str) or not session_id:
                            raise GatewayError("READY omitted session_id")
                        state.session_id = session_id
                    if event.name in (EventType.READY, EventType.RESUMED):
                        login_deadline = math.inf
                        state.auth_failures = 0
                        self._connected.add(state.index)
                        if len(self._connected) == self._expected:
                            self._ready.set()
                    try:
                        queue.put_nowait(event)
                    except asyncio.QueueFull:
                        # Reconnect from the last processed sequence, leaving this event for replay.
                        raise _Reconnect("QQ dispatch queue full") from None
                    if event.sequence is not None:
                        state.received = event.sequence
        finally:
            self._connected.discard(state.index)
            self._ready.clear()
            try:
                await _cancel((receiver,))
                if not worker.done():
                    async with asyncio.timeout(options.drain_timeout):
                        await queue.join()
            except TimeoutError:
                logger.warning("Timed out draining QQ shard %s", state.index)
            finally:
                await _cancel((worker,))
                self._workers.discard(worker)

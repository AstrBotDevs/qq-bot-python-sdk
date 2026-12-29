"""Scripted gateway peers speaking real WebSocket frames over loopback."""

from __future__ import annotations

import asyncio
import time
from contextlib import suppress

import pytest
from aiohttp import web

from qqbot import EventType, GatewayError, Intents, WebSocketOptions


def policy(**overrides):
    values = {
        "initial_backoff": 0.01,
        "max_reconnects": 3,
        "handshake_timeout": 1,
        "drain_timeout": 0.3,
    }
    return WebSocketOptions(**{**values, **overrides})


def ready(seq=1):
    return {
        "op": 0,
        "t": "READY",
        "s": seq,
        "d": {"user": {"id": "bot"}, "session_id": "session"},
    }


def message(seq):
    return {
        "op": 0,
        "id": f"e-{seq}",
        "s": seq,
        "t": "GROUP_AT_MESSAGE_CREATE",
        "d": {
            "id": f"m-{seq}",
            "content": "hi",
            "group_openid": "group",
            "author": {"member_openid": "u"},
        },
    }


class GatewayPeer:
    def __init__(
        self, qq, scenario, *, interval=1000, shards=1, max_concurrency=8, remaining=100
    ):
        self.scenario = scenario
        self.interval = interval
        self.logins = []
        self.errors = []
        self.timestamps = []
        qq.replies.append(
            {
                "url": qq.ws_url,
                "shards": shards,
                "session_start_limit": {
                    "max_concurrency": max_concurrency,
                    "remaining": remaining,
                    "total": 100,
                    "reset_after": 60000,
                },
            }
        )
        qq.websocket = self.connect

    async def connect(self, request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        try:
            await ws.send_json({"op": 10, "d": {"heartbeat_interval": self.interval}})
            login = await ws.receive_json(timeout=1)
            self.logins.append(login)
            self.timestamps.append(time.monotonic())
            await self.scenario(ws, len(self.logins), login)
        except Exception as error:
            self.errors.append(error)
        finally:
            with suppress(ConnectionResetError):
                await ws.close()
        return ws


async def run(bot, **kwargs):
    await asyncio.wait_for(bot.start(**{"options": policy(), **kwargs}), timeout=3)
    assert not bot.websocket.running and not bot.websocket.ready
    assert not any(t.get_name().startswith("qqbot-") for t in asyncio.all_tasks())


async def test_ready_heartbeat_and_resume_including_empty_resumed_data(bot, qq):
    events = []
    heartbeats = []

    async def scenario(ws, n, login):
        if n == 1:
            await ws.send_json(ready())
            await ws.send_json(message(9))
            heartbeats.append(await ws.receive_json())
            await ws.send_json({"op": 11})
            await ws.send_json({"op": 1, "d": 44})
            heartbeats.append(await ws.receive_json())
            await ws.send_json({"op": 7})
        else:
            await ws.send_json(message(10))
            await ws.send_json({"op": 0, "s": 11, "t": "RESUMED", "d": ""})
            await ws.receive()

    @bot.on("*")
    async def dispatch(event):
        events.append((event.name, event.sequence))
        if event.name == "RESUMED":
            bot.stop()

    peer = GatewayPeer(qq, scenario, interval=50)
    mask = Intents.INTERACTION | Intents.GROUP_AND_C2C_EVENT
    await run(bot, intents=mask)
    assert not peer.errors
    assert qq.calls[0].path == "/gateway/bot"
    assert len(peer.logins) == 2
    assert peer.logins[0]["op"] == 2
    assert peer.logins[0]["d"]["intents"] == int(mask)
    assert peer.logins[0]["d"]["shard"] == [0, 1]
    assert peer.logins[0]["d"]["token"] == "QQBot token-1"
    assert peer.logins[1] == {
        "op": 6,
        "d": {"token": "QQBot token-1", "session_id": "session", "seq": 9},
    }
    assert heartbeats == [{"op": 1, "d": 9}, {"op": 11, "d": 44}]
    assert events == [
        ("READY", 1),
        ("GROUP_AT_MESSAGE_CREATE", 9),
        ("GROUP_AT_MESSAGE_CREATE", 10),
        ("RESUMED", 11),
    ]


async def test_slow_handler_does_not_block_heartbeat_or_order(bot, qq):
    release = asyncio.Event()
    events = []
    heartbeats = []

    async def scenario(ws, n, login):
        await ws.send_json(ready())
        await ws.send_json(message(2))
        await ws.send_json(message(3))
        for _ in range(2):
            heartbeats.append(await ws.receive_json())
            await ws.send_json({"op": 11})
        release.set()
        await ws.receive()

    @bot.on_message
    async def handler(event):
        events.append(event.id)
        if event.sequence == 2:
            await release.wait()
            raise ValueError("handler failed")
        await event.reply("ok")
        bot.stop()

    peer = GatewayPeer(qq, scenario, interval=40)
    await run(bot, options=policy(use_gateway_bot=False))
    assert qq.calls[0].path == "/gateway"
    assert qq.calls[1].body["msg_id"] == "m-3"
    assert not peer.errors
    assert heartbeats == [{"op": 1, "d": 3}] * 2
    assert events == ["m-2", "m-3"]


async def test_missing_ack_reconnects_and_invalid_session_reidentifies(bot, qq):
    async def scenario(ws, n, login):
        if n == 1:
            await ws.send_json(ready())
            assert (await ws.receive_json())["op"] == 1
            await ws.receive()  # No heartbeat ACK.
        elif n == 2:
            await ws.send_json({"op": 9, "d": False})
        else:
            await ws.send_json(ready(10))
            await ws.receive()

    @bot.on("READY")
    async def stop(event):
        if event.sequence == 10:
            bot.stop()

    peer = GatewayPeer(qq, scenario, interval=35)
    await run(bot)
    assert not peer.errors
    assert [login["op"] for login in peer.logins] == [2, 6, 2]


@pytest.mark.parametrize(
    ("close_code", "action"), [(4006, 2), (4007, 2), (4008, 6), (4009, 6), (4902, 2)]
)
async def test_close_code_recovery_policy(qq, bot, close_code, action):
    async def scenario(ws, n, login):
        if n == 1:
            await ws.send_json(ready())
            await ws.close(code=close_code)
        else:
            await ws.send_json(ready(2))
            await ws.receive()

    @bot.on(EventType.READY)
    async def stop(event):
        if event.sequence == 2:
            bot.stop()

    peer = GatewayPeer(qq, scenario)
    await run(bot, shard=(1, 3))
    assert not peer.errors and len(peer.logins) == 2
    assert peer.logins[0]["d"]["shard"] == [1, 3]
    assert peer.logins[1]["op"] == action


@pytest.mark.parametrize("code", [4001, 4002, 4010, 4011, 4012, 4013, 4014, 4914, 4915])
async def test_fatal_close_does_not_reconnect(qq, bot, code):
    async def scenario(ws, n, login):
        await ws.close(code=code)

    peer = GatewayPeer(qq, scenario)
    with pytest.raises(GatewayError) as exc:
        await run(bot)
    assert exc.value.code == code and len(peer.logins) == 1


async def test_failures_stop_after_budget_and_invalid_auth_only_refreshes_once(qq, bot):
    async def scenario(ws, n, login):
        await ws.send_json({"op": 9})

    peer = GatewayPeer(qq, scenario)
    with pytest.raises(GatewayError, match="IDENTIFY"):
        await run(bot)
    assert [frame["d"]["token"] for frame in peer.logins] == ["QQBot token-1", "QQBot token-2"]


async def test_all_recommended_shards_and_session_start_rate_limit(qq, bot, monkeypatch):
    monkeypatch.setattr("qqbot.websocket._WINDOW_SECONDS", 0.08)

    async def scenario(ws, n, login):
        await ws.send_json(ready())
        await ws.receive()

    peer = GatewayPeer(qq, scenario, shards=3, max_concurrency=2)
    async with asyncio.timeout(3):
        job = asyncio.create_task(bot.start(options=policy()))
        try:
            await bot.websocket.wait_ready()
            assert bot.websocket.ready
            with pytest.raises(RuntimeError, match="already running"):
                await bot.start()
        finally:
            bot.stop()
            await job
    assert sorted(x["d"]["shard"] for x in peer.logins) == [[0, 3], [1, 3], [2, 3]]
    assert peer.timestamps[-1] - peer.timestamps[0] > 0.04
    assert not bot.websocket.running


async def test_stop_interrupts_backoff_and_cancellation_releases_workers(qq, bot):
    closed = asyncio.Event()

    async def scenario(ws, n, login):
        await ws.close(code=4009)
        closed.set()

    peer = GatewayPeer(qq, scenario)
    async with asyncio.timeout(2):
        job = asyncio.create_task(bot.start(options=policy(initial_backoff=30)))
        await closed.wait()
        await bot.close()
        await job
    assert bot.closed and not bot.websocket.running
    assert len(peer.logins) == 1


async def test_external_cancellation_does_not_leak_tasks(qq, bot):
    async def scenario(ws, n, login):
        await ws.send_json(ready())
        await ws.receive()

    GatewayPeer(qq, scenario)
    job = asyncio.create_task(bot.start(options=policy()))
    await asyncio.wait_for(bot.websocket.wait_ready(), 1)
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    assert not bot.websocket.running
    assert not any(t.get_name().startswith("qqbot-") for t in asyncio.all_tasks())


async def test_server_session_quota_and_malformed_discovery(bot, qq):
    qq.replies.extend(
        [
            {"url": qq.ws_url, "session_start_limit": {"remaining": 0}},
            {"url": "http://not-gateway.example/"},
            {"url": qq.ws_url, "shards": -1},
        ]
    )
    for match in ("quota", "URL", "shard"):
        with pytest.raises(GatewayError, match=match):
            await run(bot)
    with pytest.raises(ValueError):
        await bot.start(shard=(2, 2))


async def test_dispatch_queue_pressure_resumes_after_processed_event(qq, bot):
    first = asyncio.Event()
    release = asyncio.Event()
    seen = []

    async def scenario(ws, n, login):
        if n == 1:
            await ws.send_json(ready())
            await ws.send_json(message(2))
            await first.wait()
            await ws.send_json(message(3))
            await ws.send_json(message(4))
            await asyncio.sleep(0.05)
            release.set()
        else:
            await ws.send_json(message(4))
            await ws.send_json({"op": 0, "s": 5, "t": "RESUMED", "d": ""})
            await ws.receive()

    @bot.on_message
    async def handle(event):
        seen.append(event.sequence)
        if event.sequence == 2:
            first.set()
            await release.wait()
        if event.sequence == 4:
            bot.stop()

    peer = GatewayPeer(qq, scenario)
    await run(bot, options=policy(queue_size=1))
    assert seen == [2, 3, 4] and peer.logins[1]["d"]["seq"] == 3


async def test_rejected_hello_is_bounded(qq, bot):
    async def scenario(request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"op": 10, "d": {"heartbeat_interval": 0}})
        await ws.receive()
        return ws

    qq.replies.append({"url": qq.ws_url})
    qq.websocket = scenario
    with pytest.raises(GatewayError, match="limit reached"):
        await run(bot, options=policy(max_reconnects=0))


async def test_discovery_retry_observer_and_recovery(qq, bot):
    notifications = []
    qq.replies.append({})

    async def scenario(ws, n, login):
        await ws.send_json(ready())
        await ws.receive()

    @bot.on(EventType.READY)
    async def done(event):
        bot.stop()

    GatewayPeer(qq, scenario)
    await run(bot, options=policy(on_reconnect=notifications.append))
    assert len(notifications) == 1
    assert notifications[0].attempt == 1
    assert notifications[0].shard_id is None
    assert 0 < notifications[0].delay < 1


async def test_hello_failure_does_not_consume_identify_quota(qq, bot):
    events = []

    async def scenario(ws, n, login):
        await ws.send_json(ready())
        await ws.receive()

    @bot.on(EventType.READY)
    async def done(event):
        bot.stop()

    peer = GatewayPeer(qq, scenario, remaining=1, max_concurrency=1)

    async def broken_hello(request):
        qq.websocket = peer.connect
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json({"op": 10, "d": {}})
        await ws.close()
        return ws

    qq.websocket = broken_hello
    await run(bot, options=policy(on_reconnect=events.append))
    assert len(peer.logins) == 1
    assert len(events) == 1 and events[0].shard_id == 0


@pytest.mark.parametrize("stream", [False, True], ids=["echo", "streaming"])
async def test_example_program_handles_gateway_then_replies_over_rest(
    bot, qq, monkeypatch, stream
):
    from examples import echo, streaming

    example = streaming if stream else echo
    monkeypatch.setenv("QQ_APP_ID", "1234")
    monkeypatch.setenv("QQ_APP_SECRET", "fake-secret")
    monkeypatch.setattr(example, "Client", lambda app_id, secret: bot)

    async def scenario(ws, number, login):
        await ws.send_json(ready())
        await ws.send_json(
            {
                "op": 0,
                "s": 2,
                "t": "C2C_MESSAGE_CREATE",
                "d": {
                    "id": "input",
                    "author": {"user_openid": "friend"},
                    "content": "/stream" if stream else "/ping",
                },
            }
        )
        async for packet in ws:
            if packet.json()["op"] == 1:
                await ws.send_json({"op": 11})

    async def last_frame(call):
        bot.stop()
        return {"id": "receipt"}

    peer = GatewayPeer(qq, scenario)
    if stream:
        qq.replies.append({"id": "first"})
    qq.replies.append(last_frame)
    await asyncio.wait_for(example.main(), timeout=5)
    assert not peer.errors
    assert bot.closed
    assert qq.calls[0].path == "/gateway/bot"
    assert all(c.body["msg_id"] == "input" for c in qq.calls[1:])
    if stream:
        assert [c.path for c in qq.calls[1:]] == ["/v2/users/friend/stream_messages"] * 2
        first, last = qq.calls[1:]
        assert (first.body["input_state"], last.body["input_state"]) == (1, 20)
        assert last.body["stream_msg_id"] == "first"
        assert [item["text"] for item in last.body["suggest_prompt"]] == [
            "展开第一段",
            "总结一下",
        ]
    else:
        assert len(qq.calls) == 2
        assert qq.calls[1].path == "/v2/users/friend/messages"
        assert qq.calls[1].body["content"] == "pong"


async def test_client_close_inside_own_handler_can_finish_without_deadlock(bot, qq):
    finished = asyncio.Event()

    async def scenario(ws, n, login):
        await ws.send_json(ready())
        await ws.receive()

    @bot.on(EventType.READY)
    async def close(event):
        await bot.close()
        finished.set()

    GatewayPeer(qq, scenario)
    await run(bot)
    assert finished.is_set() and bot.closed
    await bot.close()
    with pytest.raises(RuntimeError, match="closed"):
        await bot.start()


async def test_cancelled_slow_delivery_resumes_from_last_completed_sequence(bot, qq):
    began = asyncio.Event()
    cancelled = asyncio.Event()
    processed = []

    async def scenario(ws, n, login):
        if n == 1:
            await ws.send_json(ready(10))
            await ws.send_json(message(11))
            await began.wait()
            await ws.send_json({"op": 7})
        else:
            await ws.send_json(message(11))
            await ws.send_json({"op": 0, "s": 12, "t": "RESUMED", "d": ""})
            await ws.receive()

    @bot.on_message
    async def slow(event):
        if not began.is_set():
            began.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()
        processed.append(event.sequence)
        bot.stop()

    peer = GatewayPeer(qq, scenario)
    await run(bot, options=policy(drain_timeout=0.05))
    assert cancelled.is_set() and processed == [11]
    assert [login["op"] for login in peer.logins] == [2, 6]
    assert peer.logins[1]["d"]["seq"] == 10


@pytest.mark.parametrize("broken", ["malformed", "invalid", "timeout", "dispatch"])
async def test_unusable_session_backs_off_then_recovers_and_isolates_observers(
    qq, bot, broken, caplog
):
    retries = []

    def observer(info):
        retries.append(info)
        raise RuntimeError("Observer should not interrupt recovery")

    async def scenario(ws, n, login):
        if n == 2:
            await ws.send_json(ready())
        elif broken == "malformed":
            await ws.send_str("{")
        elif broken == "invalid":
            await ws.send_json({"op": False})
        elif broken == "dispatch":
            await ws.send_json({"op": 0, "t": "READY", "d": None})
        await ws.receive()

    @bot.on(EventType.READY)
    async def stop(event):
        bot.stop()

    peer = GatewayPeer(qq, scenario)
    await run(bot, options=policy(handshake_timeout=0.4, on_reconnect=observer))
    assert len(peer.logins) == 2
    assert len(retries) == 1 and retries[0].shard_id == 0
    assert "observer failed" in caplog.text


async def test_ready_without_session_id_fails_and_stops_all_shards(bot, qq):
    async def scenario(ws, n, login):
        frame = ready()
        if login["d"]["shard"][0] == 1:
            del frame["d"]["session_id"]
        await ws.send_json(frame)
        await ws.receive()

    GatewayPeer(qq, scenario, shards=2)
    with pytest.raises(GatewayError, match="session_id"):
        await run(bot)
    assert not bot.websocket.running and not bot.websocket.ready
    assert not any(t.get_name().startswith("qqbot-") for t in asyncio.all_tasks())

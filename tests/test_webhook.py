"""Published QQ interoperability vectors and HTTP callback delivery tests."""

import asyncio
import json
import time

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from qqbot import Client, GroupMessage, Webhook, verify_signature


def signed(data, *, ts=None):
    raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
    ts = str(int(time.time()) if ts is None else ts)
    key = Ed25519PrivateKey.from_private_bytes((b"fake-secret" * 3)[:32])
    signature = key.sign(ts.encode() + raw).hex()
    return raw, {
        "x-signature-ed25519": signature,
        "X-Signature-Timestamp": ts,
        "X-Bot-Appid": "1234",
    }


def event(n=1):
    return {
        "op": 0,
        "t": "GROUP_MESSAGE_CREATE",
        "id": f"event-{n}",
        "d": {
            "id": f"msg-{n}",
            "content": "你好",
            "group_openid": "g",
            "author": {"member_openid": "u"},
        },
    }


def test_verify_exact_bytes_against_node_crypto():
    # https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/interface-framework/sign.html
    secret = "naOC0ocQE3shWLAfffVLB1rhYPG7"
    body = b'{ "op": 0,"d": {}, "t": "GATEWAY_EVENT_NAME"}'
    # The wiki signature does not correspond to the displayed UTF-8 body.
    printed = (
        "865ad13a61752ca65e26bde6676459cd36cf1be609375b37bd62af366e1dc25a"
        "8dc789ba7f14e017ada3d554c671a911bfdf075ba54835b23391d509579ed002"
    )
    assert not verify_signature(secret, "1725442341", printed, body)
    # Independently produced by node:crypto for the bytes above, using the public demo seed.
    signature = (
        "2eb9983ebb8bb209e78fd095942f58e442656656e7975d01e64f9023a84b7c96"
        "4290fdd40e5500c33867ccfe9563b7e0b6bac0e1d42c13e787b304fd51f71102"
    )
    assert verify_signature(secret, "1725442341", signature, body)
    assert not verify_signature(secret, "1725442341", signature, body + b" ")
    assert not verify_signature(secret, "1725442342", signature, body)


def test_tencent_botgo_callback_vector():
    # Public fixture from tencent-connect/botgo, interaction/signature/interaction_test.go.
    body = (
        '{"id":"ROBOT1.0_veoihSEXDc8Q.g-6eLpNIa11bH8MisOjn-m-LKxCPntMk6exUXgcWCGpVO7'
        'L2QKTNZzjZzFFDSbiOFcqAPWyVA!!","content":"哦一下","timestamp":"2024-10-15T16:33:15+08:00",'
        '"author":{"id":"675860273","user_openid":"675860273"}}'
    ).encode()
    signature = (
        "e949b5b94ef4103df903fb031d1d16e358db3db83e79e117edd404c8508be3ce"
        "8a76d7bad1bed353194c126a1a5915b4ad8b5288c1191cc53a12acffccd82004"
    )
    assert verify_signature("123456abcdef", "1728981195", signature, body)


async def test_qq_published_challenge_vector():
    # https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/webhook.html
    async with Client("11111111", "DG5g3B4j9X2KOErG") as client:
        body = b'{"d":{"plain_token":"Arq0D5A61EgUu4OxUvOp","event_ts":"1725442341"},"op":13}'
        response = await Webhook(client).handle(body, {"X-Bot-Appid": "11111111"})
        assert response.status == 200
        assert response.body == {
            "plain_token": "Arq0D5A61EgUu4OxUvOp",
            "signature": (
                "87befc99c42c651b3aac0278e71ada338433ae26fcb24307bdc5ad38c1adc2d0"
                "1bcfcadc0842edac85e85205028a1132afe09280305f13aa6909ffc2d652c706"
            ),
        }


@pytest.mark.parametrize(
    "data",
    [
        None,
        "string",
        {},
        {"event_ts": 1, "plain_token": "text"},
        {"event_ts": "1", "plain_token": '{"op":0}'},
        {"event_ts": "1\n", "plain_token": "valid"},
        {"event_ts": "1", "plain_token": "text\n"},
        {"event_ts": "1" * 17, "plain_token": "ok"},
        {"event_ts": "1", "plain_token": "a" * 129},
    ],
)
async def test_unsigned_validation_only_accepts_strict_challenges(bot, data):
    response = await Webhook(bot).handle(json.dumps({"op": 13, "d": data}).encode(), {})
    assert response.status == 400 and "signature" not in response.body


async def test_reject_unverified_malformed_or_stale_events(bot):
    webhook = Webhook(bot)
    calls = []

    @bot.on("*")
    async def count(item):
        calls.append(item)

    body, headers = signed(event())
    bad = signed({"op": 13, "d": {"plain_token": "test", "event_ts": "1"}})[0]
    for data, hdr, status in [
        (body, {}, 401),
        (body + b" ", headers, 401),
        (body, {**headers, "X-Bot-Appid": "other"}, 403),
        (body, {**headers, "x-signature-ed25519": "A" * 128}, 401),
        (body, {**headers, "x-signature-ed25519": "!@"}, 401),
        (bad, headers, 401),
        (*signed(event(), ts=int(time.time()) - 600), 401),
        (*signed(event(), ts=int(time.time()) + 600), 401),
        (*signed(b""), 400),
        (*signed(b"\xff"), 400),
        (*signed(b"null"), 400),
        (*signed({"op": False}), 400),
        (*signed({"op": 2}), 400),
        (*signed({"op": 0}), 400),
    ]:
        assert (await webhook.handle(data, hdr)).status == status
    assert calls == []
    assert (await webhook.handle(*signed({"op": 1, "d": 123}))).body == {"op": 11, "d": 123}


async def test_concurrent_retries_share_an_ack_and_preserve_event_fields(qq, bot):
    entered = asyncio.Event()
    release = asyncio.Event()
    webhook = Webhook(bot)
    seen = []

    @bot.on_message
    async def reply(msg: GroupMessage):
        seen.append(msg)
        entered.set()
        await release.wait()
        await msg.reply("ack")

    payload = signed(event())
    first = asyncio.create_task(webhook.handle(*payload))
    await asyncio.wait_for(entered.wait(), 1)
    others = [asyncio.create_task(webhook.handle(*payload)) for _ in range(5)]
    await asyncio.sleep(0)
    release.set()
    results = await asyncio.gather(first, *others)
    # Even when the event envelope changes, the repeated message must not run twice.
    results.append(await webhook.handle(*signed({**event(), "id": "retry"})))
    assert len(seen) == len(qq.calls) == 1
    assert seen[0].content == "你好" and seen[0].author.member_openid == "u"
    assert all(r.status == 200 and r.body == {"op": 12, "d": 0} for r in results)


async def test_failure_and_cancellation_allow_redelivery(bot):
    webhook = Webhook(bot)
    attempts = 0
    entered = asyncio.Event()

    @bot.on("*")
    async def handler(evt):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise RuntimeError("not delivered")
        if attempts == 2:
            entered.set()
            await asyncio.Event().wait()

    payload = signed({"op": 0, "id": "evt", "t": "FUTURE", "d": {}})
    assert (await webhook.handle(*payload)).body == {"op": 12, "d": 1}
    job = asyncio.create_task(webhook.handle(*payload))
    await asyncio.wait_for(entered.wait(), 1)
    duplicate = asyncio.create_task(webhook.handle(*payload))
    await asyncio.sleep(0)
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    assert (await duplicate).body == {"op": 12, "d": 1}
    assert (await webhook.handle(*payload)).body == {"op": 12, "d": 0}
    assert attempts == 3


async def test_bounded_cache_ttl_and_backpressure(bot, monkeypatch):
    hook = Webhook(bot, capacity=1, max_inflight=1, dedup_ttl=5)
    seen = []
    now = 100.0

    class Clock:
        @staticmethod
        def monotonic():
            return now

        time = staticmethod(time.time)

    monkeypatch.setattr("qqbot.webhook.time", Clock)

    @bot.on_message
    async def accept(msg):
        seen.append(msg.id)
        if len(seen) == 1:
            assert (await hook.handle(*signed(event(99)))).body["d"] == 1

    for n in [1, 1, 2, 1]:
        await hook.handle(*signed(event(n)))
    assert seen == ["msg-1", "msg-2", "msg-1"]
    now += 6
    await hook.handle(*signed(event()))
    assert seen[-2:] == ["msg-1"] * 2


async def test_aiohttp_real_callback_and_size_limit(bot):
    hook = Webhook(bot, max_body_size=1024)
    app = web.Application()
    app.router.add_post("/callback", hook.aiohttp_handler)
    async with TestClient(TestServer(app)) as client:
        raw, headers = signed(event())
        response = await client.post("/callback", data=raw, headers=headers)
        assert response.status == 200
        assert await response.json() == {"op": 12, "d": 0}
        assert (await client.post("/callback", data=b"x" * 1025)).status == 413
        assert (await client.post("/callback", data=raw)).status == 401
        assert (await client.get("/callback")).status == 405


async def test_asgi_accepts_chunked_body_without_reserializing(bot):
    raw, headers = signed(event())
    request = {
        "type": "http",
        "method": "POST",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
    }
    chunks = [
        {"type": "http.request", "body": raw[:15], "more_body": True},
        {"type": "http.request", "body": raw[15:]},
    ]
    response = []

    async def receive():
        return chunks.pop(0)

    async def send(message):
        response.append(message)

    hook = Webhook(bot)
    await hook.asgi(request, receive, send)
    assert response[0]["status"] == 200 and json.loads(response[1]["body"]) == {
        "op": 12,
        "d": 0,
    }
    await hook.asgi({**request, "method": "GET"}, receive, send)
    assert response[2]["status"] == 405
    chunks.append({"type": "http.disconnect"})
    await hook.asgi(request, receive, send)
    assert len(response) == 4


async def test_aiohttp_example_ack_send_deduplicate_and_shutdown(qq, bot):
    from examples.webhook_server import create_app

    payload = event()
    payload["t"] = "GROUP_AT_MESSAGE_CREATE"
    payload["d"]["content"] = "<@bot> /ping"
    raw, headers = signed(payload)
    async with TestClient(TestServer(create_app(bot))) as client:
        for _ in range(2):
            response = await client.post("/qq/callback", data=raw, headers=headers)
            assert await response.json() == {"op": 12, "d": 0}
    assert bot.closed
    assert len(qq.calls) == 1
    assert qq.calls[0].body == {
        "msg_id": "msg-1",
        "msg_type": 0,
        "msg_seq": 1,
        "content": "pong",
    }

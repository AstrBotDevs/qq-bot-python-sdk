import asyncio
import base64

import aiohttp
import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from qqbot.errors import APIError, RegistrationError, RegistrationExpired
from qqbot.registration import (
    BindStatus,
    BindTask,
    BotRegistration,
    decrypt_secret,
    generate_bind_key,
    parse_bind_result,
)


def seal(key: str, plaintext: bytes = b"bound-secret") -> str:
    nonce = bytes(range(12))
    encrypted = AESGCM(base64.b64decode(key)).encrypt(nonce, plaintext, None)
    return base64.b64encode(nonce + encrypted).decode()


async def test_create_resume_and_wait(qq):
    qq.replies.append({"retcode": "0", "data": {"task_id": "job +/?&"}})
    async with BotRegistration(base_url=qq.url) as registration:
        task = await registration.create()
    assert (
        task.qr_url == f"{qq.url}/qqbot/openclaw/connect.html?task_id=job%20%2B%2F%3F%26&_wv=2"
    )
    assert len(base64.b64decode(task.bind_key)) == 32
    assert task.bind_key not in repr(task)
    assert task.bind_key not in task.qr_url
    assert qq.calls[0].path == "/lite/create_bind_task"
    assert qq.calls[0].body == {"key": task.bind_key}
    qq.replies.extend(
        [
            {"data": {}},
            {"retcode": 0, "data": {"status": "1"}},
            {
                "data": {
                    "status": 2,
                    "bot_appid": 1234,
                    "bot_encrypt_secret": seal(task.bind_key),
                    "user_openid": "usr",
                }
            },
        ]
    )
    resumed = BindTask(task.task_id, task.bind_key)
    async with BotRegistration(base_url=qq.url, interval=0.001) as other:
        assert (await other.poll(resumed)).status == BindStatus.NONE
        credentials = await other.wait(resumed, timeout=1)
    assert (credentials.app_id, credentials.secret, credentials.user_openid) == (
        "1234",
        "bound-secret",
        "usr",
    )
    assert credentials.secret not in repr(credentials)
    assert len(qq.calls) == 4
    for poll in qq.calls[1:]:
        assert poll.path == "/lite/poll_bind_result"
        assert poll.body == {"task_id": task.task_id}
        assert "Authorization" not in poll.headers
    assert not qq.auth


async def test_expiry_failure_and_timeout_do_not_create_more_tasks(qq):
    qq.replies.extend(
        [
            {"retcode": 0, "data": {"task_id": "job"}},
            {"data": {"status": 3}},
            {"retcode": 9, "msg": "refused"},
            {"data": {"status": 1}},
        ]
    )
    async with aiohttp.ClientSession() as session:
        async with BotRegistration(base_url=qq.url, session=session) as registration:
            task = await registration.create(source="third party")
            assert task.qr_url.endswith("?task_id=job&source=third%20party&_wv=2")
            with pytest.raises(RegistrationExpired):
                await registration.wait(task)
            with pytest.raises(APIError, match="refused") as exc:
                await registration.poll(task)
            assert exc.value.code == 9
            with pytest.raises(TimeoutError):
                await registration.wait(task, timeout=0.05)
        assert not session.closed
    assert len(qq.calls) == 4


def test_wrong_key_corrupt_tag_truncated_ciphertext_and_bad_utf8_are_rejected():
    key = generate_bind_key()
    payload = seal(key)
    damaged = bytearray(base64.b64decode(payload))
    damaged[-1] ^= 1
    for encrypted, candidate_key in [
        (payload, generate_bind_key()),
        (payload, "$"),
        (base64.b64encode(damaged).decode(), key),
        (seal(key, b"\xff"), key),
        ("not-base64", key),
        ("AA==", key),
    ]:
        with pytest.raises(RegistrationError) as exc:
            decrypt_secret(encrypted, candidate_key)
        assert key not in str(exc.value)
        assert payload not in str(exc.value)


@pytest.mark.parametrize(
    "data", [{"status": 2}, {"status": "?"}, {"status": True}, {"status": 5}]
)
def test_malformed_result_is_never_silently_treated_as_pending(data):
    with pytest.raises(RegistrationError):
        parse_bind_result(data, generate_bind_key())


async def test_cancellation_during_wait(qq):
    polled = asyncio.Event()

    async def pending(call):
        polled.set()
        return {"data": {"status": 1}}

    qq.replies.append(pending)
    async with BotRegistration(base_url=qq.url) as registration:
        task = asyncio.create_task(registration.wait(BindTask("job", generate_bind_key())))
        await asyncio.wait_for(polled.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert len(qq.calls) == 1


async def test_binding_errors_do_not_echo_task_keys_or_ids(qq):
    async def failure(call):
        return {"retcode": 1, "msg": str(call.body), "data": call.body}

    qq.replies.extend([failure, failure])
    async with BotRegistration(base_url=qq.url) as registration:
        with pytest.raises(APIError) as create:
            await registration.create()
        assert qq.calls[0].body["key"] not in repr(create.value)
        assert create.value.data is None
        with pytest.raises(APIError) as poll:
            await registration.poll(BindTask("private-task-id", generate_bind_key()))
        assert "private-task-id" not in str(poll.value)
        assert poll.value.data is None

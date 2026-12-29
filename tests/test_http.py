import asyncio

import aiohttp
import pytest
from aiohttp import web

from qqbot._http import HTTP, Credentials, segment
from qqbot.errors import (
    APIError,
    AuthenticationError,
    ProtocolError,
    RateLimitError,
    TransportError,
)


def transport(qq, *, timeout=1.0, session=None, retries=2):
    return HTTP(
        Credentials("1234", "fake-secret"),
        base_url=qq.url,
        token_url=None,
        session=session,
        timeout=timeout,
        max_retries=retries,
    )


async def test_concurrent_login_and_expiry_share_refresh(qq):
    count = 18
    all_requested = asyncio.Event()

    async def unauthorized(call):
        if len(qq.calls) == count:
            all_requested.set()
        await all_requested.wait()
        return {"err_code": 40011027, "message": "expired"}

    qq.replies.extend([unauthorized] * count)
    async with transport(qq) as http:
        await asyncio.gather(*(http.request("GET", "/test") for _ in range(count)))
    assert len(qq.auth) == 2
    assert all(
        req.body == {"appId": "1234", "clientSecret": "fake-secret"}
        and "Authorization" not in req.headers
        and req.method == "POST"
        for req in qq.auth
    )
    assert [req.headers["Authorization"] for req in qq.calls] == [
        *["QQBot token-1"] * count,
        *["QQBot token-2"] * count,
    ]


async def test_token_errors_on_http_200_and_non_json(qq):
    qq.tokens.extend(
        [
            {"code": "100016", "message": "bad credentials"},
            web.Response(text="bad JSON"),
            {"access_token": "token"},
            {"access_token": "token", "expires_in": 0},
            {"access_token": "token", "expires_in": "3600"},
        ]
    )
    async with transport(qq) as http:
        with pytest.raises(AuthenticationError) as exc:
            await http.token()
        assert exc.value.code == 100016
        assert exc.value.status == 200
        assert "fake-secret" not in str(exc.value)
        for _ in range(3):
            with pytest.raises(ProtocolError):
                await http.token()
        assert await http.token() == "token"
    assert not qq.calls


async def test_no_unbounded_refresh_and_no_implicit_retry_on_permissions_or_limit(qq):
    qq.replies.extend(
        [
            {"err_code": 40011027},
            {"err_code": 40011027},
            web.json_response(
                {"code": 40034105, "message": "group disabled"},
                status=403,
                headers={"X-Tps-trace-ID": "header-id"},
            ),
            web.json_response(
                {"err_code": "40034145", "trace_id": "body-id"},
                status=429,
                headers={"Retry-After": "3"},
            ),
            web.Response(status=502, text="upstream html"),
            web.Response(status=302, headers={"Location": "/another"}),
        ]
    )
    async with transport(qq) as http:
        with pytest.raises(AuthenticationError):
            await http.request("GET", "/test")
        with pytest.raises(APIError) as exc:
            await http.request("GET", "/test")
        assert (exc.value.code, exc.value.trace_id) == (40034105, "header-id")
        with pytest.raises(RateLimitError) as limit:
            await http.request("GET", "/test")
        assert limit.value.retry_after == 3
        assert limit.value.trace_id == "body-id"
        for status in (502, 302):
            with pytest.raises(APIError) as failure:
                await http.request("GET", "/test")
            assert failure.value.status == status
    assert len(qq.auth) == 2
    assert len(qq.calls) == 6


async def test_retry_keeps_dedup_key_and_skips_ambiguous_writes(qq, monkeypatch):
    delays = []

    async def delay(value):
        delays.append(value)

    monkeypatch.setattr("qqbot._http.asyncio.sleep", delay)
    error = {"err_code": 50055001, "message": "try later"}
    qq.replies.extend([error, error, {"id": "sent"}, error, error, error, error])
    async with transport(qq) as http:
        payload = {"msg_seq": 1, "msg_id": "unique", "content": "hello"}
        assert await http.request("POST", "/send", json=payload) == {"id": "sent"}
        assert [r.body for r in qq.calls] == [payload] * 3
        assert len(delays) == 2
        assert 1 <= delays[0] <= 2 and 2 <= delays[1] <= 3
        with pytest.raises(APIError):
            await http.request("POST", "/send", json={"content": "hello"})
        assert len(qq.calls) == 4
        with pytest.raises(APIError):
            await http.request("GET", "/test")
        assert len(qq.calls) == 7


async def test_charset_success_audit_empty_response_and_session_ownership(qq):
    audit = {"code": 304023, "data": {"message_audit": {"audit_id": "queued"}}}
    qq.replies.extend(
        [
            web.Response(text='{"result":1}', content_type="application/json", charset="utf-8"),
            web.json_response(audit, status=202),
            web.Response(status=204),
            web.Response(status=200),
            web.Response(text="not json"),
        ]
    )
    async with aiohttp.ClientSession() as session:
        async with transport(qq, session=session) as http:
            assert await http.request("GET", "/test") == {"result": 1}
            assert await http.request("POST", "/test") == audit
            for _ in range(2):
                assert await http.request("DELETE", "/test") == {}
            with pytest.raises(ProtocolError):
                await http.request("GET", "/test")
        assert not session.closed
        with pytest.raises(RuntimeError, match="closed"):
            await http.token()


async def test_opaque_ids_and_invalid_paths(qq):
    async with transport(qq) as http:
        for path in ("https://elsewhere.example/", "//other", "/../other", "/x?y=1", "/a#b"):
            with pytest.raises(ValueError):
                await http.request("GET", path)
        assert not qq.auth
        await http.request("GET", "/name/" + segment("a/b +?#中"))
        assert qq.calls[0].raw_path == "/name/a%2Fb%20%2B%3F%23%E4%B8%AD"


async def test_timeout_is_never_interpreted_as_a_successful_message(qq):
    unblock = asyncio.Event()

    async def stalled(call):
        await unblock.wait()
        return {}

    qq.replies.append(stalled)
    async with transport(qq, timeout=0.05) as http:
        try:
            with pytest.raises(TransportError):
                await http.request("POST", "/test")
            assert len(qq.calls) == 1
        finally:
            unblock.set()


async def test_extension_request_preserves_json_null_and_encodes_paths_once(qq, bot):
    body = {"remove": None, "empty": "", "keep": False, "config": {"key": None}}
    await bot.request(
        "patch",
        "/v2/扩展 路径/a%2Fb",
        json=body,
        params={"show": False, "page": 0, "omit": None},
    )
    call = qq.calls[0]
    assert call.method == "PATCH"
    assert call.body == body
    assert call.query == {"show": "false", "page": "0"}
    assert call.raw_path.split("?")[0] == "/v2/%E6%89%A9%E5%B1%95%20%E8%B7%AF%E5%BE%84/a%2Fb"
    await bot.users.share_link()
    assert qq.calls[1].body == {}


@pytest.mark.parametrize("path", ["/a/%2E%2e/route", "/line\tbreak", "/bell\x07", "/bad\\name"])
async def test_extension_paths_reject_encoded_parent_and_control_characters(qq, bot, path):
    with pytest.raises(ValueError):
        await bot.request("GET", path)
    assert not qq.auth


async def test_credential_echoes_are_redacted_from_public_errors(qq):
    qq.tokens.append(
        {
            "err_code": 100016,
            "message": "Authorization rejected for fake-secret",
            "data": {"clientSecret": "fake-secret"},
        }
    )
    qq.replies.append(
        {
            "err_code": "ERR: token-2",
            "message": "QQBot token-2 was rejected",
            "trace_id": "fake-secret",
            "data": {"reason": "expired"},
        }
    )
    async with transport(qq) as http:
        with pytest.raises(AuthenticationError) as auth:
            await http.token()
        assert "fake-secret" not in repr(auth.value)
        assert auth.value.data is None
        with pytest.raises(APIError) as failure:
            await http.request("GET", "/users/@me")
        assert "token-2" not in str(failure.value)
        assert "fake-secret" not in str(failure.value)
        assert failure.value.data == {"reason": "expired"}


async def test_closing_client_during_login_cannot_repopulate_cache_or_leak_session(qq):
    started = asyncio.Event()
    release = asyncio.Event()

    async def delay(call):
        started.set()
        await release.wait()
        return {"access_token": "late", "expires_in": 7200}

    qq.tokens.append(delay)
    async with aiohttp.ClientSession() as session, asyncio.timeout(3):
        http = transport(qq, session=session)
        tasks = [asyncio.create_task(http.token()) for _ in range(2)]
        await started.wait()
        await http.close()
        release.set()
        for task in tasks:
            with pytest.raises(RuntimeError, match="closed"):
                await task
        assert len(qq.auth) == 1
        assert http._token is None and not session.closed


async def test_cancelled_login_can_be_replaced_without_a_hanging_lock(qq):
    started = asyncio.Event()
    release = asyncio.Event()

    async def delay(call):
        started.set()
        await release.wait()
        return {"access_token": "stale", "expires_in": 7200}

    qq.tokens.append(delay)
    async with transport(qq) as http, asyncio.timeout(3):
        task = asyncio.create_task(http.token())
        try:
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await http.token() == "token-2"
        finally:
            release.set()
        assert len(qq.auth) == 2


async def test_invalid_auth_response_is_never_used_to_build_headers(bot, qq):
    qq.tokens.extend(
        [
            [{"access_token": "unexpected-list"}],
            {"access_token": "token", "expires_in": True},
            {"access_token": "bad\r\nheader", "expires_in": "7200"},
            {"access_token": "", "expires_in": "7200"},
        ]
    )
    for _ in range(4):
        with pytest.raises(ProtocolError):
            await bot.users.me()
    assert not qq.calls


def test_invalid_endpoints_credentials_and_limits_rejected_at_construction():
    from qqbot import Client

    for app_id, secret in (("", "s"), ("a\r\nb", "s"), ("123", " ")):
        with pytest.raises(ValueError):
            Client(app_id, secret)
    for url in ("http://example.org/", "https://u:p@host", "https://host?token=x", "/api"):
        with pytest.raises(ValueError):
            Client("123", "s", base_url=url)
    for option in ({"max_retries": float("inf")}, {"max_retries": -1}, {"timeout": 0}):
        with pytest.raises(ValueError):
            Client("123", "s", **option)

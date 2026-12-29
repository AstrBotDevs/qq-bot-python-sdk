import asyncio
import base64
import hashlib

import aiohttp
import pytest
from aiohttp import web

from qqbot import APIError, Client, FileType, ProtocolError, UploadError
from qqbot.api._upload import LocalFile, UploadPlan


def digest(data):
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def plan(qq, first=0, concurrency=2):
    return {
        "upload_id": "up",
        "block_size": "4",
        "parts": [
            {
                "index": n + first,
                "presigned_url": qq.url + f"/store/{n}?sign=raw%2B%2F%3D&key=x+y",
                "block_size": "2" if n == 2 else "4",
            }
            for n in [2, 0, 1]
        ],
        "upload_config": {"concurrency": concurrency, "retry_delay": 0, "retry_timeout": 10},
    }


@pytest.mark.parametrize(("group", "first"), [(True, 0), (False, 1)])
async def test_partition_validate_report_and_merge_without_auth_leaks(
    qq, tmp_path, group, first
):
    file = tmp_path / "paper.bin"
    file.write_bytes(b"0123456789")
    active = 0
    peak = 0
    two_active = asyncio.Event()

    async def route(call):
        nonlocal active, peak
        if call.method == "PUT":
            active += 1
            peak = max(peak, active)
            if active == 2:
                two_active.set()
            await asyncio.wait_for(two_active.wait(), 1)
            active -= 1
            return web.Response(status=200)
        return {}

    qq.replies.extend(
        [
            {"data": plan(qq, first)},
            *[route] * 6,
            {"data": {"file_info": "media", "file_uuid": "uuid", "ttl": 12}},
        ]
    )
    async with (
        aiohttp.ClientSession(headers={"X-Private": "do-not-send"}) as session,
        Client("bot", "secret", session=session, base_url=qq.url) as bot,
    ):
        upload = bot.files.upload_group if group else bot.files.upload_c2c
        result = await upload("target", FileType.FILE, path=file)
    assert result["file_info"] == "media"
    assert peak == 2
    root = "/v2/groups/target" if group else "/v2/users/target"
    assert qq.calls[0].path == root + "/upload_prepare"
    data = file.read_bytes()
    assert qq.calls[0].body == {
        "file_name": "paper.bin",
        "file_type": 4,
        "file_size": "10",
        "md5": digest(data),
        "sha1": hashlib.sha1(data, usedforsecurity=False).hexdigest(),
        "md5_10m": digest(data),
    }
    for n, part in enumerate([b"0123", b"4567", b"89"]):
        put = next(c for c in qq.calls if c.path == f"/store/{n}")
        assert put.raw_path.endswith("?sign=raw%2B%2F%3D&key=x+y")
        assert "Authorization" not in put.headers and "X-Private" not in put.headers
        assert put.body == part
        report = next(
            c
            for c in qq.calls
            if c.path == root + "/upload_part_finish" and c.body["part_index"] == n + first
        )
        assert report.body == {
            "upload_id": "up",
            "part_index": n + first,
            "block_size": str(len(part)),
            "md5": digest(part),
        }
        assert qq.calls.index(report) > qq.calls.index(put)
        assert report.headers["Authorization"] == "QQBot token-1"
    assert qq.calls[-1].path == root + "/files"
    assert qq.calls[-1].body == {
        "file_name": "paper.bin",
        "file_type": 4,
        "upload_id": "up",
        "srv_send_msg": False,
    }


def test_exact_qq_checksum_boundary_and_changes(tmp_path):
    path = tmp_path / "large.bin"
    content = b"z" * 10_002_432 + b"!" * 16
    path.write_bytes(content)
    snapshot = LocalFile.inspect(path)
    assert snapshot.md5_10m == digest(content[:-16]) != snapshot.md5
    path.write_bytes(b"other")
    with pytest.raises(UploadError, match="changed"):
        snapshot.read_part(0, 2)


@pytest.mark.parametrize(
    "issue", ["gap", "duplicate", "size", "wrong-start", "insecure", "invalid-config"]
)
def test_plan_must_cover_every_byte_exactly_once(qq, issue):
    info = plan(qq)
    match issue:
        case "gap":
            info["parts"].pop()
        case "duplicate":
            info["parts"][0]["index"] = 0
        case "size":
            info["parts"][1]["block_size"] = "1"
        case "wrong-start":
            info["parts"][1]["index"] = 7
        case "insecure":
            info["parts"][0]["presigned_url"] = "http://example.com/upload"
        case "invalid-config":
            info["upload_config"]["retry_delay"] = "NaN"
    with pytest.raises(UploadError):
        UploadPlan.parse(info, 10, local=True)


async def test_failed_put_cancels_other_tasks_and_never_merges(bot, qq, tmp_path):
    path = tmp_path / "x"
    path.write_bytes(b"0123456789")
    unblock = asyncio.Event()

    async def hang(call):
        await unblock.wait()
        return {}

    qq.replies.extend([plan(qq), web.Response(status=403), hang])
    try:
        with pytest.raises(UploadError, match="403") as error:
            await asyncio.wait_for(bot.files.upload_group("g", 4, path=path), 1)
        assert "sign=" not in str(error.value)
        assert not any(t.get_name() == "qqbot-upload" for t in asyncio.all_tasks())
        assert not any(c.path.endswith(("/upload_part_finish", "/files")) for c in qq.calls)
    finally:
        unblock.set()


async def test_storage_retry_does_not_retry_file_quota_error(qq, bot, tmp_path):
    path = tmp_path / "x"
    path.write_bytes(b"0123456789")
    qq.replies.extend(
        [plan(qq, concurrency=1), web.Response(status=503), {}, {"code": 40093002}]
    )
    with pytest.raises(APIError) as error:
        await bot.files.upload_c2c("u", 4, path=path)
    assert error.value.code == 40093002
    assert len(qq.calls) == 4
    assert qq.calls[1].body == qq.calls[2].body == b"0123"


async def test_inline_upload_and_one_step_send(qq, bot):
    qq.replies.extend([{"file_info": "abc"}, {"id": "already sent"}, {}])
    await bot.files.upload_c2c("u", FileType.IMAGE, file_data=b"img", file_name="image.png")
    assert qq.calls[0].body == {
        "file_data": base64.b64encode(b"img").decode(),
        "file_name": "image.png",
        "file_type": 1,
        "srv_send_msg": False,
    }
    result = await bot.files.upload_group(
        "g", 2, url="https://example.org/a.mp4", srv_send_msg=True
    )
    assert result["id"] == "already sent"
    with pytest.raises(ProtocolError):
        await bot.files.upload_group("g", 2, url="https://example.org/a.mp4")
    for args in [
        {"url": "https://example.org", "file_data": b"bad"},
        {"file_data": b"needs name"},
        {"file_name": "a", "file_data": "!not base64!"},
        {"file_name": "a", "file_data": b"x" * (5 * 1024**2 + 1)},
    ]:
        with pytest.raises(ValueError):
            await bot.files.upload_group("g", 1, **args)
    assert len(qq.calls) == 3


async def test_markdown_material_checks_etag_and_preserves_content_type(qq, bot, tmp_path):
    data = b"test png"
    path = tmp_path / "report.PNG"
    path.write_bytes(data)
    prepare = {"upload_id": "asset", "presigned_url": qq.url + "/object"}
    qq.replies.extend(
        [
            prepare,
            web.Response(headers={"ETag": f'"{digest(data)}"'}),
            {"image_id": "id", "url": "qqbot-media://image/v1/ref"},
            prepare,
            web.Response(headers={"ETag": '"wrong"'}),
        ]
    )
    result = await bot.images.upload(path)
    assert result["url"] == "qqbot-media://image/v1/ref"
    assert qq.calls[0].body == {
        "file_name": "report.PNG",
        "file_size": len(data),
        "content_type": "image/png",
        "md5": digest(data),
        "sha1": hashlib.sha1(data, usedforsecurity=False).hexdigest(),
    }
    assert qq.calls[1].headers["Content-Type"] == "image/png"
    assert qq.calls[1].body == data and "Authorization" not in qq.calls[1].headers
    assert qq.calls[2].body == {"upload_id": "asset", "md5": digest(data)}
    with pytest.raises(UploadError, match="ETag"):
        await bot.images.upload(data, file_name="image.png")
    assert len(qq.calls) == 5
    with pytest.raises(ValueError):
        await bot.images.upload(data, file_name="unsafe.svg")


async def test_explicit_bdh_error_retries_same_part_and_merge_only(qq, bot, tmp_path):
    failure = {"err_code": 40093001, "message": "BDH unavailable"}
    path = tmp_path / "report.bin"
    path.write_bytes(b"0123456789")
    qq.replies.extend(
        [
            plan(qq, concurrency=1),
            {},
            failure,
            {},
            {},
            {},
            {},
            {},
            failure,
            {"file_info": "ready"},
            failure,
            failure,
        ]
    )
    result = await bot.files.upload_c2c("u", 4, path=path)
    assert result["file_info"] == "ready"
    assert qq.calls[2].body == qq.calls[3].body
    assert qq.calls[8].body == qq.calls[9].body
    for options in ({"upload_id": "up", "srv_send_msg": True}, {"file_data": b"x"}):
        with pytest.raises(APIError) as error:
            await bot.files.upload_group("g", 4, file_name=path.name, **options)
        assert error.value.code == 40093001
    assert len(qq.calls) == 12

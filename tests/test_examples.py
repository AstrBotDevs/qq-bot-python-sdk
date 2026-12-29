import os
from functools import partial

import pytest

from examples.register_bot import check_output, save_credentials
from qqbot import Client, Credentials
from tools import live_check


def test_qr_example_never_overwrites_or_prints_credentials(tmp_path, capsys):
    path = tmp_path / ".env"
    check_output(path)
    credentials = Credentials("id", "private-example-value")
    save_credentials(path, credentials)
    assert path.read_text() == "QQ_APP_ID='id'\nQQ_APP_SECRET='private-example-value'\n"
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0
    with pytest.raises(SystemExit):
        check_output(path)
    with pytest.raises(FileExistsError):
        save_credentials(path, Credentials("another", "secret"))
    output = capsys.readouterr()
    assert credentials.secret not in output.out + output.err
    with pytest.raises(ValueError):
        save_credentials(tmp_path / "bad", Credentials("id", "secret\ninjection"))


async def test_read_only_live_check_does_not_print_peer_data_or_make_writes(
    qq, monkeypatch, capsys
):
    monkeypatch.setattr(live_check, "Client", partial(Client, base_url=qq.url))
    qq.replies.extend(
        [
            {"username": "private-name"},
            {"url": "wss://example.org"},
            {"url": "wss://example.org", "shards": 1},
            [],
            {"items": []},
            {"is_end": True},
            {"images": []},
        ]
    )
    assert (
        await live_check.check(
            "id", "private-secret", extended=True, websocket=False, trust_env=False
        )
        == 0
    )
    output = capsys.readouterr()
    assert "private-" not in output.out + output.err
    assert "token-1" not in output.out + output.err
    assert len(qq.calls) == 7 and all(c.method == "GET" for c in qq.calls)


async def test_successful_registration_example_end_to_end(qq, tmp_path, monkeypatch, capsys):
    import base64

    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    from examples import register_bot
    from qqbot import BotRegistration

    pytest.importorskip("qrcode")
    monkeypatch.setattr(
        register_bot, "BotRegistration", partial(BotRegistration, base_url=qq.url)
    )

    async def completed(call):
        assert call.body == {"task_id": "job"}
        key = base64.b64decode(qq.calls[0].body["key"])
        nonce = bytes(range(12))
        sealed = AESGCM(key).encrypt(nonce, b"local-example-credential", None)
        return {
            "data": {
                "status": 2,
                "bot_appid": 1234,
                "bot_encrypt_secret": base64.b64encode(nonce + sealed).decode(),
            }
        }

    qq.replies.extend([{"data": {"task_id": "job"}}, completed])
    path = tmp_path / "credentials.env"
    await register_bot.main(path)
    assert path.read_text() == "QQ_APP_ID='1234'\nQQ_APP_SECRET='local-example-credential'\n"
    output = capsys.readouterr()
    assert "凭证已保存" in output.out
    assert "local-example-credential" not in output.out + output.err
    assert qq.calls[0].body["key"] not in output.out + output.err
    assert [call.path for call in qq.calls] == [
        "/lite/create_bind_task",
        "/lite/poll_bind_result",
    ]
    assert not qq.auth

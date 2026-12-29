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

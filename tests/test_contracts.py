"""Exercise every documented method against an HTTP server, without QQ credentials."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from qqbot import ProtocolError

# Route templates are transcribed from QQ's documentation in docs/api.md.
REFERENCE = Path(__file__).parents[1] / "docs" / "api.md"
ROUTES = {
    name: (verb, path)
    for name, verb, path in re.findall(
        r"`(\w+\.\w+)` \| `(GET|POST|PUT|PATCH|DELETE) (/[^`]+)`",
        REFERENCE.read_text(encoding="utf-8"),
    )
}
IDS = {
    "group_openid": "group",
    "group_id": "group",
    "user_openid": "user",
    "user_id": "user",
    "guild_id": "guild",
    "channel_id": "channel",
    "member_openid": "member",
    "role_id": "5",
    "message_id": "msg",
    "strategy_id": "st",
    "panel_id": "p",
    "interaction_id": "action",
    "thread_id": "thread",
    "image_id": "asset",
    "type": "1",
    "id": "12",
}


@dataclass(frozen=True)
class Call:
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = field(default_factory=dict)
    body: dict[str, Any] | None = None
    query: dict[str, Any] = field(default_factory=dict)
    reply: Any = field(default_factory=dict)


def query(*args, **params):
    return Call(args, params, query=params)


def body(*args, **params):
    return Call(args, params, body=params)


PANEL = {"items": [{"type": "command", "name": "/help"}]}
MENU = {"items": [{"type": "send_message", "name": "帮助", "send_message": "帮助"}]}
HASHES = {"file_name": "a.png", "file_size": 25, "md5": "m", "sha1": "s", "md5_10m": "p"}
IMAGE = {
    "file_name": "a.png",
    "file_size": 25,
    "md5": "m",
    "sha1": "s",
    "content_type": "image/png",
}
PART = {"block_size": 25, "md5": "m"}
MUTE = [{"op": "del", "member_openid": "m", "mute_expire_at": ""}]
ROLE_BODY = {"channel": {"id": "channel"}}
REACTION = ("channel", "msg", 1, "12")
FILE_URL = "https://example.org/demo.png"
CHAT = {"msg_type": 0, "content": "hi", "msg_id": "source", "msg_seq": 1}
CASES = {
    "users.me": Call(),
    "users.get": Call(("user",)),
    "users.share_link": Call(("cb",), body={"callback_data": "cb"}),
    "gateway.get": Call(),
    "gateway.bot": Call(),
    "messages.send_c2c": Call(("user", "hi"), {"msg_id": "source", "msg_seq": 1}, CHAT),
    "messages.send_group": Call(("group", "hi"), {"msg_id": "source", "msg_seq": 1}, CHAT),
    "messages.recall_c2c": Call(("user", "msg")),
    "messages.recall_group": Call(("group", "msg")),
    "messages.send_stream": Call(
        ("user", "text"),
        {"input_state": 1, "index": 0, "input_mode": "replace", "msg_seq": 1},
        {
            "input_state": 1,
            "input_mode": "replace",
            "index": 0,
            "msg_seq": 1,
            "content_type": "markdown",
            "content_raw": "text",
        },
    ),
    "messages.send_channel": Call(("channel", "test"), body={"content": "test"}),
    "messages.send_dm": Call(("guild", "test"), body={"content": "test"}),
    "messages.create_dm": Call(
        ("user", "guild"), body={"recipient_id": "user", "source_guild_id": "guild"}
    ),
    "messages.recall_channel": Call(
        ("channel", "msg"), {"hidetip": True}, query={"hidetip": "true"}
    ),
    "messages.recall_dm": Call(("guild", "msg"), query={"hidetip": "false"}),
    "messages.get_channel": Call(("channel", "msg")),
    "groups.get": Call(("group",)),
    "groups.bot_state": Call(("group",)),
    "groups.announcements": query("group", cursor="", limit=10),
    "groups.members": query("group", cursor="A+=/"),
    "groups.member": Call(("group", "member")),
    "groups.remove_members": Call(("group", ["x", "y"]), body={"member_openids": ["x", "y"]}),
    "groups.join_requests": query("group", cursor="next", limit=2),
    "groups.review_join_request": body(
        "group",
        "member",
        op="decline",
        join_request_id="j",
        reject_reason="closed",
        add_to_member_blacklist=False,
    ),
    "groups.blacklist": query("group", cursor="c", limit=100),
    "groups.update_blacklist": body("group", op="del", member_openids=["a", "b"]),
    "groups.mute_settings": Call(("group",)),
    "groups.update_mutes": body("group", members=MUTE),
    "strategies.list": query(cursor="cursor", limit=10),
    "strategies.create": body(group_ids=[123456], is_enable="off", remark="测试"),
    "strategies.update": body(
        "st", group_action={"op": "add", "group_openids": ["a"]}, remark=""
    ),
    "strategies.delete": Call(("st",)),
    "strategies.execute": Call(("st",), body={}),
    "strategies.update_whitelist": body("st", op="add", whitelist_users=["123456"]),
    "menu.get": Call(),
    "menu.update": body(menu=MENU),
    "panels.list": query(scope="c2c", cursor="pos", limit=20),
    "panels.get": Call(("p",)),
    "panels.create": body(
        scope="group", panel=PANEL, target_type="specific", group_openids=["a"]
    ),
    "panels.update": body("p", panel=PANEL),
    "panels.update_targets": body("p", op="del", user_openids=["user"]),
    "panels.delete": Call(("p",)),
    "interactions.ack": Call(("action",), body={"code": 0}),
    "images.prepare": Call(kwargs=IMAGE, body=IMAGE),
    "images.complete": body(upload_id="up", md5="m"),
    "images.list": query(cursor="c"),
    "images.delete": Call(("asset",)),
    "guilds.list": Call(
        kwargs={"after": "a", "limit": 10}, query={"after": "a", "limit": 10}, reply=[]
    ),
    "guilds.get": Call(("guild",)),
    "guilds.members": Call(
        ("guild",), {"after": "0", "limit": 100}, query={"after": "0", "limit": 100}, reply=[]
    ),
    "guilds.member": Call(("guild", "user")),
    "guilds.remove_member": body(
        "guild", "user", add_blacklist=False, delete_history_msg_days=0
    ),
    "guilds.roles": Call(("guild",)),
    "guilds.role_members": query("guild", "5", start_index="next", limit=400),
    "guilds.create_role": body("guild", name="new", color=4278190080, hoist=0),
    "guilds.update_role": body("guild", "5", name="changed", hoist=1),
    "guilds.delete_role": Call(("guild", "5")),
    "guilds.add_member_role": Call(
        ("guild", "user", "5"), {"channel_id": "channel"}, ROLE_BODY
    ),
    "guilds.remove_member_role": Call(
        ("guild", "user", "5"), {"channel_id": "channel"}, ROLE_BODY
    ),
    "guilds.mute": Call(("guild",), {"seconds": 60}, {"mute_seconds": "60"}),
    "guilds.mute_member": Call(("guild", "user"), {"until": 1}, {"mute_end_timestamp": "1"}),
    "guilds.mute_members": Call(
        ("guild", ["a"]), {"seconds": 0}, {"mute_seconds": "0", "user_ids": ["a"]}
    ),
    "guilds.message_settings": Call(("guild",)),
    "guilds.api_permissions": Call(("guild",)),
    "guilds.request_permission": Call(
        ("guild", "channel"),
        {"path": "/guilds/{guild_id}", "method": "get", "desc": "test"},
        {
            "api_identify": {"path": "/guilds/{guild_id}", "method": "GET"},
            "channel_id": "channel",
            "desc": "test",
        },
    ),
    "channels.get": Call(("channel",)),
    "channels.list": Call(("guild",), reply={"channels": []}),
    "channels.create": Call(
        ("guild", "test"),
        {"channel_type": 0, "private_user_ids": ["x"]},
        {"type": 0, "name": "test", "private_user_ids": ["x"]},
    ),
    "channels.update": body("channel", position=0, speak_permission=1),
    "channels.delete": Call(("channel",)),
    "channels.online_count": Call(("channel",)),
    "channels.member_permissions": Call(("channel", "user")),
    "channels.update_member_permissions": Call(
        ("channel", "user"), {"add": 1, "remove": 0}, {"add": "1", "remove": "0"}
    ),
    "channels.role_permissions": Call(("channel", "5")),
    "channels.update_role_permissions": Call(("channel", "5"), {"remove": 4}, {"remove": "4"}),
    "channels.pins": Call(("channel",)),
    "channels.pin": Call(("channel", "msg")),
    "channels.unpin": Call(("channel", "msg")),
    "channels.join_mic": Call(("channel",)),
    "channels.leave_mic": Call(("channel",)),
    "channels.audio": body(
        "channel", status=0, audio_url="https://example.org/a.wav", text="start"
    ),
    "channels.threads": Call(("channel",)),
    "channels.thread": Call(("channel", "thread")),
    "channels.create_thread": body("channel", title="test", content="aa", format=2),
    "channels.delete_thread": Call(("channel", "thread")),
    "channels.add_reaction": Call(REACTION),
    "channels.remove_reaction": Call(REACTION),
    "channels.reaction_users": query(*REACTION, limit=20),
}
for scene, target in (("group", "group"), ("c2c", "user")):
    CASES[f"files.prepare_{scene}"] = Call(
        (target, 1), HASHES, {**HASHES, "file_size": "25", "file_type": 1}
    )
    CASES[f"files.finish_{scene}_part"] = Call(
        (target, "up", 0),
        PART,
        {"upload_id": "up", "part_index": 0, "block_size": "25", "md5": "m"},
    )
    CASES[f"files.upload_{scene}"] = Call(
        (target, 1),
        {"url": FILE_URL},
        {"url": FILE_URL, "file_type": 1, "srv_send_msg": False},
        reply={"file_info": "media", "file_uuid": "x"},
    )


async def test_all_public_rest_methods_have_contracts(bot):
    public = {
        f"{name}.{method}"
        for name, resource in vars(bot).items()
        if not name.startswith("_") and name != "websocket"
        for method in dir(resource)
        if not method.startswith("_") and inspect.iscoroutinefunction(getattr(resource, method))
    }
    # Convenience functions are covered by multi-request tests.
    assert public - {"images.upload", "messages.typing"} == set(CASES) == set(ROUTES)


@pytest.mark.parametrize("name", sorted(CASES))
async def test_documented_http_contract(bot, qq, name):
    resource, func = name.split(".")
    case = CASES[name]
    qq.replies.append(case.reply)
    response = await getattr(getattr(bot, resource), func)(*case.args, **case.kwargs)
    assert len(qq.calls) == 1
    actual = qq.calls[0]
    verb, template = ROUTES[name]
    assert (actual.method, actual.path) == (verb, template.format(**IDS))
    assert actual.query == {k: str(v) for k, v in case.query.items()}
    assert actual.body == case.body
    assert actual.headers["Authorization"] == "QQBot token-1"
    if case.reply and name != "channels.list":
        assert response == case.reply


async def test_cursor_iteration_is_lazy_works_across_empty_pages_and_rejects_cycles(bot, qq):
    qq.replies.extend(
        [
            {"members": [{"member_openid": "1"}], "next_cursor": "c1"},
            {"members": [], "next_cursor": "c2"},
            {"members": [{"member_openid": "2"}], "next_cursor": "c1"},
        ]
    )
    iterator = bot.groups.iter_members("group")
    assert not qq.calls
    assert (await anext(iterator))["member_openid"] == "1"
    assert len(qq.calls) == 1
    assert (await anext(iterator))["member_openid"] == "2"
    with pytest.raises(ProtocolError, match="cursor"):
        await anext(iterator)
    assert [r.query for r in qq.calls] == [{}, {"cursor": "c1"}, {"cursor": "c2"}]


async def test_list_apis_accept_documented_array_and_envelope_forms(bot, qq):
    qq.replies.extend(
        [{"guilds": [{"id": "1"}]}, [{"id": "2"}], [], [{"user": {"id": "u"}}], []]
    )
    assert [g["id"] async for g in bot.guilds.iter_all(limit=1)] == ["1", "2"]
    assert [m["user"]["id"] async for m in bot.guilds.iter_members("guild", limit=1)] == ["u"]
    assert qq.calls[2].query["after"] == "2"
    assert qq.calls[4].query["after"] == "u"


async def test_destructive_actions_validate_scope_before_network(bot, qq):
    bad = [
        bot.guilds.mute_members("g", [], seconds=30),
        bot.guilds.mute("g"),
        bot.guilds.remove_member("g", "u", delete_history_msg_days=365),
        bot.guilds.remove_member_role("g", "u", "5"),
        bot.groups.remove_members("g", "user"),
        bot.groups.remove_members("g", ["a"] * 21),
        bot.groups.review_join_request("g", "m", "approve", add_to_member_blacklist=True),
        bot.strategies.create(group_openids=["g"], group_ids=[1]),
        bot.strategies.update_whitelist("s", "add", [1]),
        bot.panels.create("dm", PANEL, target_type="specific", user_openids=["u"]),
        bot.panels.update_targets("p", "del", group_openids=["g"], user_openids=["u"]),
    ]
    for operation in bad:
        with pytest.raises(ValueError):
            await operation
    assert not qq.auth


async def test_live_empty_panels_shape(bot, qq):
    qq.replies.extend([{"is_end": True}, {"is_end": True}])
    assert (await bot.panels.list("c2c"))["records"] == []
    assert [panel async for panel in bot.panels.iter_all("c2c")] == []
    assert len(qq.calls) == 2


async def test_reaction_users_use_limit_only_on_first_request(bot, qq):
    qq.replies.extend(
        [
            {"users": [{"id": "a"}], "cookie": "next+/=", "is_end": False},
            {"users": [{"id": "b"}], "is_end": True},
        ]
    )
    users = bot.channels.iter_reaction_users(*REACTION, limit=10)
    assert [user["id"] async for user in users] == ["a", "b"]
    assert [c.query for c in qq.calls] == [{"limit": "10"}, {"cookie": "next+/="}]
    with pytest.raises(ValueError):
        await bot.channels.reaction_users(*REACTION, cookie="x", limit=20)
    qq.replies.extend([{"cookie": "x"}, {"cookie": "x"}])
    with pytest.raises(ProtocolError):
        async for _ in bot.channels.iter_reaction_users(*REACTION):
            pass


async def test_role_members_follow_opaque_next_even_after_short_or_empty_page(bot, qq):
    qq.replies.extend(
        [
            {"data": [{"user": {"id": "one"}}], "next": "opaque+/="},
            {"data": [], "next": "third"},
            {"data": [{"user": {"id": "two"}}], "next": "0"},
        ]
    )
    iterator = bot.guilds.iter_role_members("g", "r", limit=200)
    assert not qq.calls
    assert [m["user"]["id"] async for m in iterator] == ["one", "two"]
    assert all(call.path == "/guilds/g/roles/r/members" for call in qq.calls)
    assert [call.query for call in qq.calls] == [
        {"limit": "200", "start_index": index} for index in ("0", "opaque+/=", "third")
    ]


@pytest.mark.parametrize(
    ("resource", "method", "args", "key"),
    [
        ("groups", "iter_announcements", ("g",), "announces"),
        ("groups", "iter_blacklist", ("g",), "users"),
        ("groups", "iter_join_requests", ("g",), "list"),
        ("strategies", "iter_all", (), "strategies"),
        ("images", "iter_all", (), "images"),
    ],
)
async def test_cursor_convenience_functions_keep_order_and_skip_empty_pages(
    bot, qq, resource, method, args, key
):
    qq.replies.extend(
        [
            {key: [], "next_cursor": "cursor1"},
            {key: [{"id": "1"}, {"id": "2"}], "next_cursor": "cursor2"},
            {"is_end": True},
        ]
    )
    iterator = getattr(getattr(bot, resource), method)(*args)
    assert [record["id"] async for record in iterator] == ["1", "2"]
    assert [req.query for req in qq.calls] == [{}, {"cursor": "cursor1"}, {"cursor": "cursor2"}]


@pytest.mark.parametrize(
    "page",
    [{"members": [], "is_end": False}, {"members": [None]}, {"members": [], "next_cursor": 0}],
)
async def test_incomplete_page_is_reported_instead_of_silently_ending(bot, qq, page):
    qq.replies.append(page)
    with pytest.raises(ProtocolError):
        await anext(bot.groups.iter_members("g"))
    assert len(qq.calls) == 1

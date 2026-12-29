import asyncio
import json

import pytest

from qqbot import (
    APIError,
    C2CMessage,
    ChannelMessage,
    DirectMessage,
    Event,
    EventType,
    GroupMessage,
    Intents,
    Interaction,
    ProtocolError,
    article_card,
    button,
    keyboard,
    parse_event,
)


def envelope(name="C2C_MESSAGE_CREATE", **fields):
    return {
        "op": 0,
        "id": "outer",
        "s": 21,
        "t": name,
        "d": {
            "id": "incoming",
            "content": "Hi",
            "author": {"id": "author", "user_openid": "friend"},
            **fields,
        },
    }


async def test_group_mentions_quotes_identity_and_private_reply_share_sequence(bot, qq):
    payload = envelope(
        "GROUP_MESSAGE_CREATE",
        group_openid="group",
        union_group_openid="global-group",
        author={
            "id": "author",
            "member_openid": "member",
            "username": "Lin",
            "member_nickname": "Nick",
            "avatar": "//host/avatar",
            "union_openid": "global-id",
            "user_openid": "friend",
        },
        mentions=[{"id": "self", "is_you": True}],
        message_type=103,
        msg_elements=[{"content": "previous", "extra": 42}],
        message_scene={
            "ext": [
                "msg_idx=REFIDX_abc==",
                "ref_msg_idx=previous==",
                "foo",
                "auth_token=redact",
            ]
        },
        attachments=[
            {
                "content_type": "voice",
                "url": "//host/x",
                "voice_wav_url": "//host/wav",
                "size": 23,
            }
        ],
        future_data={"custom": 1},
    )
    received = []

    @bot.on(EventType.GROUP_MESSAGE_CREATE)
    async def group(message: GroupMessage):
        assert message.mentioned
        assert message.author.union_openid == "global-id"
        assert message.author.member_nickname == "Nick"
        assert message.sender_id == "member"
        assert message.message_type == 103 and message.msg_elements[0]["extra"] == 42
        assert message.attachments[0].voice_wav_url == "//host/wav"
        assert message.reference_id == "REFIDX_abc=="
        assert message.message_reference.message_id == "previous=="
        assert message.raw_data["future_data"] == {"custom": 1}
        assert message.raw == payload
        assert "auth_token" not in repr(message)
        await message.reply("one", quote=True)
        await message.reply_privately("two")
        received.append(message)

    @bot.on_message
    async def all_messages(message):
        await message.reply(markdown="**three**")
        received.append(message)

    event = await bot.dispatch(payload)
    assert received == [event, event]
    assert qq.calls[0].body == {
        "content": "one",
        "msg_type": 0,
        "msg_id": "incoming",
        "msg_seq": 1,
        "message_reference": {"message_id": "REFIDX_abc=="},
    }
    assert qq.calls[1].path == "/v2/users/friend/messages"
    assert qq.calls[1].body["msg_seq"] == 2
    assert qq.calls[2].path == "/v2/groups/group/messages"
    assert qq.calls[2].body == {
        "msg_type": 2,
        "markdown": {"content": "**three**"},
        "msg_id": "incoming",
        "msg_seq": 3,
    }


@pytest.mark.parametrize(
    ("name", "cls", "path"),
    [
        ("GROUP_AT_MESSAGE_CREATE", GroupMessage, "/v2/groups/group/messages"),
        ("C2C_MESSAGE_CREATE", C2CMessage, "/v2/users/friend/messages"),
        ("AT_MESSAGE_CREATE", ChannelMessage, "/channels/channel/messages"),
        ("MESSAGE_CREATE", ChannelMessage, "/channels/channel/messages"),
        ("DIRECT_MESSAGE_CREATE", DirectMessage, "/dms/dm/messages"),
    ],
)
async def test_reply_scene_selection(bot, qq, name, cls, path):
    event = await bot.dispatch(
        envelope(name, channel_id="channel", guild_id="dm", group_openid="group")
    )
    assert isinstance(event, cls)
    assert event.event_id == "outer" and event.id == "incoming" and event.sequence == 21
    await event.reply("test")
    call = qq.calls[0]
    assert call.path == path
    assert call.body["msg_id"] == "incoming"
    if cls in {ChannelMessage, DirectMessage}:
        assert call.body == {"content": "test", "msg_id": "incoming"}
    if cls is GroupMessage:
        assert event.mentioned


async def test_c2c_concurrent_reply_numbers_and_quoting_without_msg_idx(bot, qq):
    event = await bot.dispatch(envelope())
    with pytest.raises(ProtocolError, match="msg_idx"):
        await event.reply("quoted", quote=True)
    await asyncio.gather(event.reply("a"), event.reply("b"), event.reply("c"))
    assert sorted(call.body["msg_seq"] for call in qq.calls) == [1, 2, 3]
    await event.typing(seconds=10)
    assert qq.calls[-1].body == {
        "msg_type": 6,
        "input_notify": {"input_type": 1, "input_second": 10},
        "msg_id": "incoming",
        "msg_seq": 4,
    }


async def test_interaction_ack_id_is_distinct_from_reply_id(bot, qq):
    @bot.on_interaction
    async def interact(event: Interaction):
        assert event.needs_ack and event.button_data == "value" and event.button_id == "id"
        await asyncio.gather(event.ack(), event.ack())
        assert not event.needs_ack
        await event.reply("ok")

    await bot.dispatch(
        envelope(
            "INTERACTION_CREATE",
            type=11,
            scene="group",
            group_openid="g",
            data={"resolved": {"button_data": "value", "button_id": "id"}},
        )
    )
    assert [c.path for c in qq.calls] == ["/interactions/incoming", "/v2/groups/g/messages"]
    assert qq.calls[0].body == {"code": 0}
    assert qq.calls[1].body == {"content": "ok", "msg_type": 0, "event_id": "outer"}


async def test_unknown_events_are_not_discarded_and_handlers_can_be_removed(bot):
    seen = []

    @bot.on("*")
    async def record(event: Event):
        seen.append(event)

    payload = {"op": 0, "t": "FUTURE_EVENT", "d": ["extra", 42]}
    await bot.dispatch(payload)
    bot.off("*", record)
    await bot.dispatch(payload)
    assert len(seen) == 1 and seen[0].raw == payload and seen[0].name == "FUTURE_EVENT"
    with pytest.raises(TypeError):
        bot.on("EVENT")(lambda _: None)
    with pytest.raises(RuntimeError, match="client"):
        await parse_event(envelope()).reply("offline")


@pytest.mark.parametrize(
    "payload",
    [
        {"op": False, "t": "X"},
        {"op": 0, "t": "X", "s": True},
        {"op": 0, "t": "X", "id": []},
        {"op": 0, "t": "C2C_MESSAGE_CREATE", "d": 2},
        {"op": 2, "t": "Y"},
        {"op": 0},
    ],
)
def test_malformed_dispatch(payload):
    with pytest.raises(ProtocolError):
        parse_event(payload)


def test_intents_and_all_documented_event_names():
    assert EventType.GROUP_JOIN_REQUEST.intent == 1 << 24
    assert EventType.GROUP_MEMBER_ROLE_CHANGE.intent == 1 << 25
    assert EventType.GROUP_MESSAGE_CREATE.intent == Intents.GROUP_AND_C2C_EVENT
    assert EventType.INTERACTION_CREATE.intent == 1 << 26
    assert EventType.AT_MESSAGE_CREATE.intent == 1 << 30
    for name in EventType:
        assert str(name) == name.name
        assert parse_event(envelope(name.value)).name == name


async def test_message_payloads_and_builders(qq, bot):
    keys = keyboard(
        [
            button("确定", "ok", id="confirm"),
            button("再来", "/next", action="command", enter=False),
        ]
    )
    await bot.messages.send_c2c(
        "u",
        markdown={"content": "hi", "force_verify_image_resource": False},
        keyboard=keys,
        suggest_prompt=["继续", {"text": "说明"}],
        is_wakeup=False,
    )
    assert qq.calls[0].body == {
        "msg_type": 2,
        "markdown": {"content": "hi", "force_verify_image_resource": False},
        "keyboard": keys,
        "suggest_prompt": [{"text": "继续"}, {"text": "说明"}],
        "is_wakeup": False,
    }
    assert keys["content"]["rows"][0]["buttons"][1]["action"]["enter"] is False
    card = article_card(
        "标题", "简介", url="https://example.org", pic_url="https://example.org/x.jpg"
    )
    await bot.messages.send_group("g", card=card)
    assert qq.calls[-1].body == {"msg_type": 8, "card": card}
    await bot.messages.send_group(
        "g", "caption", media={"file_info": "info", "ttl": 5, "raw_url": "secret"}
    )
    assert qq.calls[-1].body == {
        "msg_type": 7,
        "content": "caption",
        "media": {"file_info": "info"},
    }


async def test_multipart_retains_nested_fields(bot, qq, tmp_path):
    image = tmp_path / "local.jpg"
    image.write_bytes(b"\xff\xd8test")
    await bot.messages.send_channel(
        "c",
        "图",
        file_image=image,
        message_reference="quote",
        msg_id="source",
        ark={"template_id": 1},
    )
    call = qq.calls[0]
    assert call.headers["Content-Type"].startswith("multipart/form-data")
    assert call.body["file_image"] == image.read_bytes()
    assert call.body["content"] == "图"
    assert call.body["msg_id"] == "source"
    assert json.loads(call.body["message_reference"]) == {"message_id": "quote"}
    assert json.loads(call.body["ark"]) == {"template_id": 1}


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"content": "text", "markdown": "both"},
        {"msg_id": "x", "event_id": "y", "content": "hi"},
        {"msg_id": "x", "is_wakeup": True, "content": "hi"},
        {"msg_type": 7, "content": "hi"},
        {"media": "a", "card": {}},
        {"media": {}},
        {"input_notify": {"input_type": 1, "input_second": 61}},
        {"content": "text", "suggest_prompt": ["A" * 21]},
        {"content": "t", "suggest_prompt": ["x"] * 4},
        {"content": "t", "suggest_prompt": [" "]},
        {"media": "xx", "suggest_prompt": ["abc"]},
        {"content": "t", "keyboard": {"id": "xx", "content": {}}},
    ],
)
async def test_invalid_chat_options_are_rejected_before_authentication(bot, qq, options):
    with pytest.raises(ValueError):
        await bot.messages.send_c2c("u", **options)
    assert not qq.auth


async def test_stream_closes_once_and_uses_previous_id(bot, qq):
    qq.replies.extend([{"id": "a"}, {"id": "b"}, {"id": "b", "remain_msg_len": 10}])
    message = await bot.dispatch(envelope())
    async with message.stream() as stream:
        await stream.write("part 1")
        await stream.write("part 2")
    assert stream.closed and stream.last_receipt["remain_msg_len"] == 10
    with pytest.raises(RuntimeError):
        await stream.write("too late")
    assert all(c.path == "/v2/users/friend/stream_messages" for c in qq.calls)
    one, two, final = [c.body for c in qq.calls]
    assert one == {
        "input_state": 1,
        "index": 0,
        "input_mode": "append",
        "content_type": "markdown",
        "msg_id": "incoming",
        "msg_seq": 1,
        "content_raw": "part 1",
    }
    assert two == {
        **one,
        "stream_msg_id": "a",
        "index": 1,
        "msg_seq": 2,
        "content_raw": "part 2",
    }
    assert final == {
        **two,
        "stream_msg_id": "b",
        "msg_seq": 3,
        "index": 2,
        "content_raw": "",
        "input_state": 10,
    }


async def test_streaming_suggestions_and_error_do_not_send_an_extra_end_frame(bot, qq):
    qq.replies.extend([{"id": "s"}, {"id": "s"}, {"id": "s2"}, {"code": 40007}])
    async with bot.messages.stream_c2c("x", event_id="evt") as stream:
        await stream.write("hello")
        await stream.finish("!", suggest_prompt=["继续"])
    assert qq.calls[-1].body["suggest_prompt"] == [{"text": "继续"}]
    with pytest.raises(APIError):
        async with bot.messages.stream_c2c("x") as other:
            await other.write("abc")
            await other.write("def")
    assert [c.body["input_state"] for c in qq.calls] == [1, 20, 1, 1]
    async with bot.messages.stream_c2c("x"):
        pass
    assert len(qq.calls) == 4
    with pytest.raises(ProtocolError):
        async with bot.messages.stream_c2c("u") as broken:
            await broken.write("missing id")


async def test_direct_stream_validation(bot, qq):
    with pytest.raises(ValueError):
        await bot.messages.send_stream("u", "bad", index=2, input_state=1)
    with pytest.raises(ValueError):
        await bot.messages.send_stream(
            "u", "bad", index=0, input_state=10, suggest_prompt=["bad"]
        )
    assert not qq.calls


async def test_plain_and_streamed_replies_share_one_sequence_allocator(qq, bot):
    message = await bot.dispatch(envelope())
    qq.replies.extend([{"id": "stream"}, {"id": "plain"}, {"id": "stream"}])
    async with message.stream() as output:
        await output.write("one")
        await message.reply("two")
        await output.finish("three")
    assert [call.body["msg_seq"] for call in qq.calls] == [1, 2, 3]
    assert qq.calls[-1].body["index"] == 1
    assert qq.calls[-1].body["stream_msg_id"] == "stream"


async def test_auto_finish_failure_closes_stream(qq, bot):
    qq.replies.extend([{"id": "a"}, {"code": 40007}])
    with pytest.raises(APIError):
        async with bot.messages.stream_c2c("user", msg_seq=7) as stream:
            await stream.write("partial")
    assert stream.closed
    assert [call.body["msg_seq"] for call in qq.calls] == [7, 8]

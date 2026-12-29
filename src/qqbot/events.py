"""Lossless dispatch events, shared by both transports and offline replay."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast

from ._http import Object, Payload
from .api.messages import C2CStream, ImageSource, Suggestions
from .errors import ProtocolError
from .intents import EventType
from .types import (
    AutoApproved,
    Card,
    Channel,
    ContentType,
    Guild,
    GuildMember,
    InteractionCode,
    Keyboard,
    Markdown,
    Media,
    MessageReceipt,
    User,
    VerifyInfo,
)

if TYPE_CHECKING:
    from .client import Client


def _string(value: Any) -> str:
    return str(value) if isinstance(value, (int, str)) and not isinstance(value, bool) else ""


def _optional_int(value: Any) -> int | None:
    return value if type(value) is int else None


def _object(value: Any) -> Object:
    return value if isinstance(value, dict) else {}


def _objects(value: Any) -> list[Object]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


@dataclass(frozen=True, slots=True)
class Author:
    """The user or mention as received, including both group and C2C identity fields."""

    id: str
    username: str
    avatar: str = field(repr=False)
    user_openid: str
    member_openid: str
    union_openid: str
    member_nickname: str
    member_role: str
    bot: bool
    is_you: bool
    scope: str
    raw_data: Object = field(repr=False)

    @classmethod
    def from_dict(cls, data: Object) -> Author:
        return cls(
            id=_string(data.get("id")),
            username=_string(data.get("username")),
            avatar=_string(data.get("avatar")),
            user_openid=_string(data.get("user_openid")),
            member_openid=_string(data.get("member_openid")),
            union_openid=_string(data.get("union_openid")),
            member_nickname=_string(data.get("member_nickname")),
            member_role=_string(data.get("member_role")),
            bot=data.get("bot") is True,
            is_you=data.get("is_you") is True,
            scope=_string(data.get("scope")),
            raw_data=data,
        )


@dataclass(frozen=True, slots=True)
class Attachment:
    url: str = field(repr=False)
    filename: str
    content_type: str
    size: int | None
    width: int | None
    height: int | None
    voice_wav_url: str = field(repr=False)
    asr_refer_text: str = field(repr=False)
    raw_data: Object = field(repr=False)

    @classmethod
    def from_dict(cls, data: Object) -> Attachment:
        return cls(
            url=_string(data.get("url")),
            filename=_string(data.get("filename") or data.get("name")),
            content_type=_string(data.get("content_type") or data.get("contentType")),
            size=data.get("size"),
            width=data.get("width"),
            height=data.get("height"),
            voice_wav_url=_string(data.get("voice_wav_url")),
            asr_refer_text=_string(data.get("asr_refer_text")),
            raw_data=data,
        )


@dataclass(frozen=True, slots=True)
class MessageReference:
    message_id: str
    ignore_get_message_error: bool = False


class Event:
    """A dispatch envelope. raw holds the full payload and raw_data the d object."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        self.raw = payload
        self.raw_data = _object(payload.get("d"))
        self.name: str = payload["t"]
        self.event_id: str | None = payload.get("id")
        self.sequence: int | None = payload.get("s")
        self._client = client

    @property
    def client(self) -> Client:
        """The receiving client. Offline events can be inspected without credentials."""
        if self._client is None:
            raise RuntimeError("Pass a client to parse_event() to use bot methods")
        return self._client

    def __repr__(self) -> str:
        return f"{type(self).__name__}(name={self.name!r}, sequence={self.sequence!r})"


class Ready(Event):
    """A successful new gateway session. RESUMED can have string data instead."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.user = cast(User, _object(self.raw_data.get("user")))
        self.session_id = _string(self.raw_data.get("session_id"))
        self.version = _optional_int(self.raw_data.get("version"))
        shard = self.raw_data.get("shard")
        self.shard = (
            (int(shard[0]), int(shard[1]))
            if isinstance(shard, list)
            and len(shard) == 2
            and all(type(i) is int for i in shard)
            else None
        )


class FriendEvent(Event):
    """Friendship and direct-message preferences. QQ calls the user ID openid here."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        data = self.raw_data
        self.user_openid = _string(data.get("openid") or data.get("user_openid"))
        self.author = Author.from_dict(_object(data.get("author")))
        self.timestamp = _optional_int(data.get("timestamp"))
        self.scene = _optional_int(data.get("scene"))
        self.scene_param = _string(data.get("scene_param"))
        self.short_code = _string(data.get("short_code"))

    async def reply(self, content: str) -> MessageReceipt:
        """Send a passive response only for FRIEND_ADD or C2C_MSG_RECEIVE."""
        if (
            self.name not in (EventType.FRIEND_ADD, EventType.C2C_MSG_RECEIVE)
            or not self.event_id
        ):
            raise ProtocolError("Cannot reply to this friend event")
        return await self.client.messages.send_c2c(
            self.user_openid, content, event_id=self.event_id
        )


class GroupEvent(Event):
    """Group lifecycle, roles, membership, permissions and delivery preferences."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        data = self.raw_data
        self.timestamp = _optional_int(data.get("timestamp"))
        self.group_openid = _string(data.get("group_openid"))
        self.union_group_openid = _string(data.get("union_group_openid"))
        self.member_openid = _string(data.get("member_openid"))
        self.user_openid = _string(data.get("user_openid"))
        self.op_member_openid = _string(data.get("op_member_openid"))
        self.bot_openid = _string(data.get("bot_openid"))
        self.member_role = _string(data.get("member_role"))
        self.previous_member_role = _string(data.get("previous_member_role"))
        self.admin_permissions = _objects(data.get("admin_permissions"))
        self.changes = _objects(data.get("changes"))
        self.allow_proactive_msg: bool | None = data.get("allow_proactive_msg")
        self.previous_allow_proactive_msg: bool | None = data.get(
            "previous_allow_proactive_msg"
        )
        self.recv_msg_setting = _string(data.get("recv_msg_setting"))
        self.previous_recv_msg_setting = _string(data.get("previous_recv_msg_setting"))

    async def reply(self, content: str) -> MessageReceipt:
        """Use the GROUP_ADD_ROBOT event ID to reply in the new group."""
        if self.name != EventType.GROUP_ADD_ROBOT or not self.event_id:
            raise ProtocolError("Cannot reply to this group event")
        return await self.client.messages.send_group(
            self.group_openid, content, event_id=self.event_id
        )


class GroupJoinRequest(Event):
    """A request to join a QQ group. Merely receiving it performs no moderation."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        data = self.raw_data
        self.group_openid = _string(data.get("group_openid"))
        self.member_openid = _string(data.get("member_openid"))
        self.join_request_id = _string(data.get("join_request_id"))
        self.risk_tips = _string(data.get("risk_tips"))
        self.username = _string(data.get("username"))
        self.union_openid = _string(data.get("union_openid"))
        self.apply_at = _string(data.get("apply_at"))
        self.apply_source = _string(data.get("apply_source"))
        self.invited_by = _string(data.get("invited_by"))
        self.bot = data.get("bot") is True
        self.verify_info = cast(VerifyInfo, _object(data.get("verify_info")))
        self.auto_approved = cast(AutoApproved, _object(data.get("auto_approved")))

    def _request_id(self) -> str:
        if not self.join_request_id:
            raise ProtocolError("Missing join_request_id")
        return self.join_request_id

    async def approve(self) -> None:
        """Approve the specific application delivered with this event."""
        await self.client.groups.review_join_request(
            self.group_openid, self.member_openid, "approve", join_request_id=self._request_id()
        )

    async def decline(
        self, reason: str | None = None, *, blacklist: bool | None = None
    ) -> None:
        """Decline this application. Blacklisting requires explicit opt-in."""
        await self.client.groups.review_join_request(
            self.group_openid,
            self.member_openid,
            "decline",
            join_request_id=self._request_id(),
            reject_reason=reason,
            add_to_member_blacklist=blacklist,
        )


class SubscriptionStatus(Event):
    """Changes to the user's or group's subscription authorization."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.group_openid = _string(self.raw_data.get("group_openid"))
        self.user_openid = _string(self.raw_data.get("openid"))
        self.result = _objects(self.raw_data.get("result"))


class GuildEvent(Event):
    """A guild was created, updated or removed."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.guild_id = _string(self.raw_data.get("id"))
        self.op_user_id = _string(self.raw_data.get("op_user_id"))
        self.guild = cast(Guild, self.raw_data)


class ChannelEvent(Event):
    """A guild channel was created, updated or removed."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.guild_id = _string(self.raw_data.get("guild_id"))
        self.channel_id = _string(self.raw_data.get("id"))
        self.op_user_id = _string(self.raw_data.get("op_user_id"))
        self.channel = cast(Channel, self.raw_data)


class GuildMemberEvent(Event):
    """Guild membership change, including the user who performed the operation."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.guild_id = _string(self.raw_data.get("guild_id"))
        self.op_user_id = _string(self.raw_data.get("op_user_id"))
        self.member = cast(GuildMember, self.raw_data)
        self.user = Author.from_dict(_object(self.raw_data.get("user")))


class DeletedMessage(Event):
    """Deletion of a channel message or a guild DM. This cannot be replied to."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.message = _object(self.raw_data.get("message"))
        self.op_user = Author.from_dict(_object(self.raw_data.get("op_user")))
        self.message_id = _string(self.message.get("id"))
        self.channel_id = _string(self.message.get("channel_id"))
        self.guild_id = _string(self.message.get("guild_id"))


class _ChannelActivity(Event):
    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.guild_id = _string(self.raw_data.get("guild_id"))
        self.channel_id = _string(self.raw_data.get("channel_id"))


class ReactionEvent(_ChannelActivity):
    """A channel user added or removed an emoji reaction."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.user_id = _string(self.raw_data.get("user_id"))
        emoji = _object(self.raw_data.get("emoji"))
        target = _object(self.raw_data.get("target"))
        self.emoji_type = _optional_int(emoji.get("type"))
        self.emoji_id = _string(emoji.get("id"))
        self.target_type = _optional_int(target.get("type"))
        self.target_id = _string(target.get("id"))


class MessageAudit(_ChannelActivity):
    """Asynchronous moderation result for a guild message."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.audit_id = _string(self.raw_data.get("audit_id"))
        self.message_id = _string(self.raw_data.get("message_id"))
        self.audit_time = _string(self.raw_data.get("audit_time"))
        self.create_time = _string(self.raw_data.get("create_time"))
        self.seq_in_channel = _string(self.raw_data.get("seq_in_channel"))
        self.passed = self.name == EventType.MESSAGE_AUDIT_PASS


class ForumEvent(_ChannelActivity):
    """Forum threads, posts, replies and publication review results."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        data = self.raw_data
        self.author_id = _string(data.get("author_id"))
        self.thread_info = _object(data.get("thread_info"))
        self.post_info = _object(data.get("post_info"))
        self.reply_info = _object(data.get("reply_info"))
        info = self.reply_info or self.post_info or self.thread_info or data
        self.thread_id = _string(info.get("thread_id"))
        self.post_id = _string(info.get("post_id"))
        self.reply_id = _string(info.get("reply_id"))
        self.task_id = _string(data.get("task_id"))
        self.result = _optional_int(data.get("result"))
        self.err_msg = _string(data.get("err_msg"))


class AudioEvent(_ChannelActivity):
    """Playback, microphone and audio/live channel membership notifications."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        self.user_id = _string(self.raw_data.get("user_id"))
        self.channel_type = _optional_int(self.raw_data.get("channel_type"))
        self.audio_url = _string(self.raw_data.get("audio_url"))
        self.text = _string(self.raw_data.get("text"))


class Message(Event):
    """Message shared fields. Use isinstance to narrow the scene."""

    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        data = self.raw_data
        self.id = _string(data.get("id"))
        self.content = _string(data.get("content"))
        self.timestamp = _string(data.get("timestamp"))
        self.author = Author.from_dict(_object(data.get("author")))
        self.mentions = [Author.from_dict(user) for user in _objects(data.get("mentions"))]
        self.attachments = [Attachment.from_dict(x) for x in _objects(data.get("attachments"))]
        self.message_type: int | None = data.get("message_type")
        self.message_scene = _object(data.get("message_scene"))
        self.msg_elements = _objects(data.get("msg_elements"))
        self.ark_data = _object(data.get("ark_data"))
        self.nudge = _object(data.get("nudge"))
        self.channel_id = _string(data.get("channel_id"))
        self.guild_id = _string(data.get("guild_id"))
        self.group_openid = _string(data.get("group_openid"))
        self.union_group_openid = _string(data.get("union_group_openid"))
        self.group_name = _string(data.get("group_name"))
        self.channel_name = _string(data.get("channel_name"))
        self.member = _object(data.get("member"))
        self.mention_everyone = data.get("mention_everyone") is True
        self.seq_in_channel = _string(data.get("seq_in_channel"))
        self._next_seq = 1
        reference = _object(data.get("message_reference"))
        reference_id = _string(reference.get("message_id")) or self.scene_value("ref_msg_idx")
        self.message_reference = (
            MessageReference(reference_id, reference.get("ignore_get_message_error") is True)
            if reference_id
            else None
        )

    def scene_value(self, key: str) -> str:
        """Read one key=value from message_scene.ext, preserving '=' in the value."""
        ext = self.message_scene.get("ext")
        if isinstance(ext, list):
            for item in ext:
                if isinstance(item, str):
                    name, separator, value = item.partition("=")
                    if separator and name == key:
                        return value
        return ""

    @property
    def reference_id(self) -> str:
        """The ID to quote this message. In QQ chat this differs from the reply msg_id."""
        if isinstance(self, (GroupMessage, C2CMessage)):
            return self.scene_value("msg_idx")
        return self.id

    @property
    def sender_id(self) -> str:
        if isinstance(self, GroupMessage):
            return self.author.member_openid or self.author.id
        if isinstance(self, C2CMessage):
            return self.author.user_openid or self.author.id
        return self.author.id

    def _sequence(self, requested: int | None = None) -> int:
        # No await between reading and reserving the number, including concurrent replies.
        value = self._next_seq if requested is None else requested
        self._next_seq = max(self._next_seq, value + 1)
        return value

    async def reply(
        self,
        content: str | None = None,
        *,
        markdown: str | Markdown | None = None,
        keyboard: Keyboard | None = None,
        media: str | Media | None = None,
        card: Card | None = None,
        quote: bool = False,
        msg_seq: int | None = None,
        suggest_prompt: Suggestions | None = None,
        image: str | None = None,
        file_image: ImageSource | None = None,
    ) -> MessageReceipt:
        """Reply in the original scene. Quote uses the platform's reference index."""
        if not self.id:
            raise ProtocolError("Cannot reply to a message without an ID")
        reference = self.reference_id if quote else None
        if quote and not reference:
            raise ProtocolError("Cannot quote a message without msg_idx")
        api = self.client.messages
        if isinstance(self, (GroupMessage, C2CMessage)):
            if image is not None or file_image is not None:
                raise ValueError("For C2C and groups upload with client.files and pass media")
            if isinstance(self, GroupMessage):
                if suggest_prompt is not None:
                    raise ValueError("Suggestions are only available in C2C")
                return await api.send_group(
                    self.group_openid,
                    content,
                    msg_id=self.id,
                    msg_seq=self._sequence(msg_seq),
                    message_reference=reference,
                    markdown=markdown,
                    media=media,
                    keyboard=keyboard,
                    card=card,
                )
            return await api.send_c2c(
                self.sender_id,
                content,
                msg_id=self.id,
                msg_seq=self._sequence(msg_seq),
                message_reference=reference,
                markdown=markdown,
                media=media,
                keyboard=keyboard,
                card=card,
                suggest_prompt=suggest_prompt,
            )
        if any(value is not None for value in (media, card, suggest_prompt, msg_seq)):
            raise ValueError("Unsupported option for a guild message")
        if isinstance(self, DirectMessage):
            return await api.send_dm(
                self.guild_id,
                content,
                msg_id=self.id,
                markdown=markdown,
                keyboard=keyboard,
                message_reference=reference,
                image=image,
                file_image=file_image,
            )
        return await api.send_channel(
            self.channel_id,
            content,
            msg_id=self.id,
            markdown=markdown,
            keyboard=keyboard,
            message_reference=reference,
            image=image,
            file_image=file_image,
        )


class GroupMessage(Message):
    """Group @ messages and full-scope messages share this model."""

    @property
    def mentioned(self) -> bool:
        return self.name == EventType.GROUP_AT_MESSAGE_CREATE or any(
            m.is_you for m in self.mentions
        )

    async def reply_privately(
        self,
        content: str | None = None,
        *,
        markdown: str | Markdown | None = None,
        user_openid: str | None = None,
    ) -> MessageReceipt:
        """Reply to a group sender who is also a friend, sharing the group reply quota."""
        return await self.client.messages.send_c2c(
            user_openid or self.author.user_openid or self.sender_id,
            content,
            markdown=markdown,
            msg_id=self.id,
            msg_seq=self._sequence(),
        )


class C2CMessage(Message):
    def stream(self, *, content_type: ContentType = "markdown") -> C2CStream:
        """Create an append-mode streaming reply tied to this message."""
        return self.client.messages.stream_c2c(
            self.sender_id, msg_id=self.id, msg_seq=self._sequence, content_type=content_type
        )

    async def typing(self, seconds: int = 10) -> MessageReceipt:
        return await self.client.messages.typing(
            self.sender_id, seconds=seconds, msg_id=self.id, msg_seq=self._sequence()
        )


class ChannelMessage(Message):
    """A guild text channel message."""


class DirectMessage(Message):
    """A guild direct message. Reply using the virtual DM guild ID."""


class Interaction(Event):
    def __init__(self, payload: Object, client: Client | None = None) -> None:
        super().__init__(payload, client)
        data = self.raw_data
        self.id = _string(data.get("id"))
        interaction = _object(data.get("data"))
        interaction_type = data.get("type", interaction.get("type", 0))
        self.type = interaction_type if type(interaction_type) is int else 0
        self.chat_type = _optional_int(data.get("chat_type"))
        self.scene = _string(data.get("scene"))
        if not self.scene and self.chat_type is not None:
            self.scene = {0: "guild", 1: "group", 2: "c2c"}.get(self.chat_type, "")
        self.timestamp = _string(data.get("timestamp"))
        self.version = _optional_int(data.get("version"))
        self.application_id = _string(data.get("application_id"))
        self.group_openid = _string(data.get("group_openid"))
        self.group_member_openid = _string(data.get("group_member_openid"))
        self.user_openid = _string(data.get("user_openid"))
        self.guild_id = _string(data.get("guild_id"))
        self.channel_id = _string(data.get("channel_id"))
        self.resolved = _object(interaction.get("resolved"))
        self.button_id = _string(self.resolved.get("button_id"))
        self.button_data = _string(self.resolved.get("button_data"))
        self.feature_id = _string(self.resolved.get("feature_id"))
        self.user_id = _string(self.resolved.get("user_id"))
        self.message_id = _string(self.resolved.get("message_id"))
        self.feedback_opt = _string(self.resolved.get("feedback_opt"))
        self.checked = _optional_int(self.resolved.get("checked"))
        self.action = _string(self.resolved.get("action"))
        self.message_scene = _object(self.resolved.get("message_scene"))
        self.authorize_data = _object(self.resolved.get("authorize_data"))
        self._ack_lock = asyncio.Lock()
        self._acked = False

    @property
    def needs_ack(self) -> bool:
        return self.type in (11, 12) and not self._acked

    async def ack(self, code: int = InteractionCode.SUCCESS) -> None:
        """Send the one allowed result, coalescing concurrent acknowledgements."""
        async with self._ack_lock:
            if not self._acked:
                await self.client.interactions.ack(self.id, code)
                self._acked = True

    async def reply(
        self,
        content: str | None = None,
        *,
        markdown: str | Markdown | None = None,
        keyboard: Keyboard | None = None,
    ) -> MessageReceipt:
        """Respond to the event in the originating scene, separately from ack()."""
        if not self.event_id:
            raise ProtocolError("Interaction missing outer event ID")
        api = self.client.messages
        if self.scene == "group":
            return await api.send_group(
                self.group_openid,
                content,
                markdown=markdown,
                keyboard=keyboard,
                event_id=self.event_id,
            )
        if self.scene == "c2c":
            return await api.send_c2c(
                self.user_openid,
                content,
                markdown=markdown,
                keyboard=keyboard,
                event_id=self.event_id,
            )
        if self.scene == "guild":
            return await api.send_channel(
                self.channel_id,
                content,
                markdown=markdown,
                keyboard=keyboard,
                event_id=self.event_id,
            )
        raise ProtocolError("Unknown interaction scene")


_MODELS: dict[str, type[Event]] = {
    EventType.GUILD_MEMBER_ADD: GuildMemberEvent,
    EventType.GUILD_MEMBER_UPDATE: GuildMemberEvent,
    EventType.GUILD_MEMBER_REMOVE: GuildMemberEvent,
    EventType.MESSAGE_DELETE: DeletedMessage,
    EventType.DIRECT_MESSAGE_DELETE: DeletedMessage,
    EventType.PUBLIC_MESSAGE_DELETE: DeletedMessage,
    EventType.MESSAGE_REACTION_ADD: ReactionEvent,
    EventType.MESSAGE_REACTION_REMOVE: ReactionEvent,
    EventType.MESSAGE_AUDIT_PASS: MessageAudit,
    EventType.MESSAGE_AUDIT_REJECT: MessageAudit,
    EventType.AUDIO_OR_LIVE_CHANNEL_MEMBER_ENTER: AudioEvent,
    EventType.AUDIO_OR_LIVE_CHANNEL_MEMBER_EXIT: AudioEvent,
    EventType.AUDIO_START: AudioEvent,
    EventType.AUDIO_FINISH: AudioEvent,
    EventType.AUDIO_ON_MIC: AudioEvent,
    EventType.AUDIO_OFF_MIC: AudioEvent,
    EventType.OPEN_FORUM_THREAD_CREATE: ForumEvent,
    EventType.OPEN_FORUM_THREAD_UPDATE: ForumEvent,
    EventType.OPEN_FORUM_THREAD_DELETE: ForumEvent,
    EventType.OPEN_FORUM_POST_CREATE: ForumEvent,
    EventType.OPEN_FORUM_POST_DELETE: ForumEvent,
    EventType.OPEN_FORUM_REPLY_CREATE: ForumEvent,
    EventType.OPEN_FORUM_REPLY_DELETE: ForumEvent,
    EventType.FORUM_THREAD_CREATE: ForumEvent,
    EventType.FORUM_THREAD_UPDATE: ForumEvent,
    EventType.FORUM_THREAD_DELETE: ForumEvent,
    EventType.FORUM_POST_CREATE: ForumEvent,
    EventType.FORUM_POST_DELETE: ForumEvent,
    EventType.FORUM_REPLY_CREATE: ForumEvent,
    EventType.FORUM_REPLY_DELETE: ForumEvent,
    EventType.FORUM_PUBLISH_AUDIT_RESULT: ForumEvent,
    EventType.READY: Ready,
    EventType.GUILD_CREATE: GuildEvent,
    EventType.GUILD_UPDATE: GuildEvent,
    EventType.GUILD_DELETE: GuildEvent,
    EventType.CHANNEL_CREATE: ChannelEvent,
    EventType.CHANNEL_UPDATE: ChannelEvent,
    EventType.CHANNEL_DELETE: ChannelEvent,
    EventType.FRIEND_ADD: FriendEvent,
    EventType.FRIEND_DEL: FriendEvent,
    EventType.C2C_MSG_RECEIVE: FriendEvent,
    EventType.C2C_MSG_REJECT: FriendEvent,
    EventType.GROUP_ADD_ROBOT: GroupEvent,
    EventType.GROUP_DEL_ROBOT: GroupEvent,
    EventType.GROUP_MEMBER_ADD: GroupEvent,
    EventType.GROUP_MEMBER_REMOVE: GroupEvent,
    EventType.GROUP_MEMBER_ROLE_CHANGE: GroupEvent,
    EventType.GROUP_BOT_PERMISSION_CHANGE: GroupEvent,
    EventType.GROUP_BOT_PROACTIVE_MSG_CHANGE: GroupEvent,
    EventType.GROUP_BOT_RECV_SCOPE_CHANGE: GroupEvent,
    EventType.GROUP_JOIN_REQUEST: GroupJoinRequest,
    EventType.SUBSCRIBE_MESSAGE_STATUS: SubscriptionStatus,
    EventType.C2C_MESSAGE_CREATE: C2CMessage,
    EventType.GROUP_AT_MESSAGE_CREATE: GroupMessage,
    EventType.GROUP_MESSAGE_CREATE: GroupMessage,
    EventType.MESSAGE_CREATE: ChannelMessage,
    EventType.AT_MESSAGE_CREATE: ChannelMessage,
    EventType.DIRECT_MESSAGE_CREATE: DirectMessage,
    EventType.INTERACTION_CREATE: Interaction,
}


def parse_event(payload: Payload, *, client: Client | None = None) -> Event:
    """Parse an op=0 event without requiring a running bot. Unknown names are preserved."""
    op = payload.get("op")
    name = payload.get("t")
    if type(op) is not int or op != 0 or not isinstance(name, str) or not name:
        raise ProtocolError("Expected an op=0 dispatch with an event name")
    if payload.get("s") is not None and type(payload["s"]) is not int:
        raise ProtocolError("Invalid event sequence")
    if payload.get("id") is not None and not isinstance(payload["id"], str):
        raise ProtocolError("Invalid event ID")
    if name in _MODELS and not isinstance(payload.get("d"), dict):
        raise ProtocolError("Expected an object in the event data")
    return _MODELS.get(name, Event)(dict(payload), client)

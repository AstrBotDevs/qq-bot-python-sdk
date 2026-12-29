"""Guild channels, permissions, pinned messages, audio, forums and reactions."""

from __future__ import annotations

import builtins
from collections.abc import AsyncIterator, Sequence
from typing import cast

from .._http import Object, segment
from ..errors import ProtocolError
from ..types import (
    AudioStatus,
    Channel,
    OnlineCount,
    Permissions,
    Pins,
    ReactionUsers,
    ThreadDetail,
    ThreadFormat,
    ThreadResult,
    Threads,
    User,
)
from ._base import Resource


def _channel(channel_id: str) -> str:
    return f"/channels/{segment(channel_id)}"


def _permissions(add: int | str | None, remove: int | str | None) -> Object:
    if add is None and remove is None:
        raise ValueError("Provide at least one permission mask")
    return {
        "add": str(add) if add is not None else None,
        "remove": str(remove) if remove is not None else None,
    }


def _reaction(channel_id: str, message_id: str, emoji_type: int, emoji_id: str) -> str:
    return (
        f"{_channel(channel_id)}/messages/{segment(message_id)}"
        f"/reactions/{segment(str(emoji_type))}/{segment(emoji_id)}"
    )


class Channels(Resource):
    async def list(self, guild_id: str) -> builtins.list[Channel]:
        """Return all channels in one guild."""
        result = await self._http.array(f"/guilds/{segment(guild_id)}/channels", key="channels")
        return cast(builtins.list[Channel], result)

    async def get(self, channel_id: str) -> Channel:
        return await self._object(Channel, "GET", _channel(channel_id))

    async def create(
        self,
        guild_id: str,
        name: str,
        *,
        channel_type: int = 0,
        sub_type: int | None = None,
        position: int | None = None,
        parent_id: str | None = None,
        private_type: int | None = None,
        private_user_ids: Sequence[str] | None = None,
        speak_permission: int | None = None,
        application_id: str | None = None,
    ) -> Channel:
        """Create a guild channel. channel_type=0 creates a text channel."""
        return await self._object(
            Channel,
            "POST",
            f"/guilds/{segment(guild_id)}/channels",
            body={
                "name": name,
                "type": channel_type,
                "sub_type": sub_type,
                "position": position,
                "parent_id": parent_id,
                "private_type": private_type,
                "private_user_ids": private_user_ids,
                "speak_permission": speak_permission,
                "application_id": application_id,
            },
        )

    async def update(
        self,
        channel_id: str,
        *,
        name: str | None = None,
        position: int | None = None,
        parent_id: str | None = None,
        private_type: int | None = None,
        speak_permission: int | None = None,
    ) -> Channel:
        return await self._object(
            Channel,
            "PATCH",
            _channel(channel_id),
            body={
                "name": name,
                "position": position,
                "parent_id": parent_id,
                "private_type": private_type,
                "speak_permission": speak_permission,
            },
        )

    async def delete(self, channel_id: str) -> None:
        """Permanently delete a channel."""
        await self._http.object("DELETE", _channel(channel_id))

    async def online_count(self, channel_id: str) -> OnlineCount:
        return await self._object(OnlineCount, "GET", f"{_channel(channel_id)}/online_nums")

    async def member_permissions(self, channel_id: str, user_id: str) -> Permissions:
        return await self._object(
            Permissions, "GET", f"{_channel(channel_id)}/members/{segment(user_id)}/permissions"
        )

    async def update_member_permissions(
        self,
        channel_id: str,
        user_id: str,
        *,
        add: int | str | None = None,
        remove: int | str | None = None,
    ) -> None:
        await self._http.object(
            "PUT",
            f"{_channel(channel_id)}/members/{segment(user_id)}/permissions",
            json=_permissions(add, remove),
        )

    async def role_permissions(self, channel_id: str, role_id: str) -> Permissions:
        return await self._object(
            Permissions, "GET", f"{_channel(channel_id)}/roles/{segment(role_id)}/permissions"
        )

    async def update_role_permissions(
        self,
        channel_id: str,
        role_id: str,
        *,
        add: int | str | None = None,
        remove: int | str | None = None,
    ) -> None:
        await self._http.object(
            "PUT",
            f"{_channel(channel_id)}/roles/{segment(role_id)}/permissions",
            json=_permissions(add, remove),
        )

    async def pins(self, channel_id: str) -> Pins:
        return await self._object(Pins, "GET", f"{_channel(channel_id)}/pins")

    async def pin(self, channel_id: str, message_id: str) -> Pins:
        return await self._object(
            Pins, "PUT", f"{_channel(channel_id)}/pins/{segment(message_id)}"
        )

    async def unpin(self, channel_id: str, message_id: str) -> None:
        """Unpin one message. QQ reserves 'all' for clearing the channel's pins."""
        await self._http.object("DELETE", f"{_channel(channel_id)}/pins/{segment(message_id)}")

    async def audio(
        self,
        channel_id: str,
        status: int,
        *,
        audio_url: str | None = None,
        text: str | None = None,
    ) -> None:
        """Control playback in an audio channel. START requires audio_url."""
        if status == AudioStatus.START and not audio_url:
            raise ValueError("audio_url is required to start playback")
        await self._http.object(
            "POST",
            f"{_channel(channel_id)}/audio",
            json={"status": status, "audio_url": audio_url, "text": text},
        )

    async def join_mic(self, channel_id: str) -> None:
        await self._http.object("PUT", f"{_channel(channel_id)}/mic")

    async def leave_mic(self, channel_id: str) -> None:
        await self._http.object("DELETE", f"{_channel(channel_id)}/mic")

    async def threads(self, channel_id: str) -> Threads:
        return await self._object(Threads, "GET", f"{_channel(channel_id)}/threads")

    async def thread(self, channel_id: str, thread_id: str) -> ThreadDetail:
        return await self._object(
            ThreadDetail, "GET", f"{_channel(channel_id)}/threads/{segment(thread_id)}"
        )

    async def create_thread(
        self, channel_id: str, title: str, content: str, *, format: int = ThreadFormat.TEXT
    ) -> ThreadResult:
        """Publish a forum thread. JSON format expects a serialized rich-text document."""
        return await self._object(
            ThreadResult,
            "PUT",
            f"{_channel(channel_id)}/threads",
            body={"title": title, "content": content, "format": format},
        )

    async def delete_thread(self, channel_id: str, thread_id: str) -> None:
        await self._http.object(
            "DELETE", f"{_channel(channel_id)}/threads/{segment(thread_id)}"
        )

    async def add_reaction(
        self, channel_id: str, message_id: str, emoji_type: int, emoji_id: str
    ) -> None:
        """React to a channel message with a QQ or Unicode emoji."""
        await self._http.object("PUT", _reaction(channel_id, message_id, emoji_type, emoji_id))

    async def remove_reaction(
        self, channel_id: str, message_id: str, emoji_type: int, emoji_id: str
    ) -> None:
        await self._http.object(
            "DELETE", _reaction(channel_id, message_id, emoji_type, emoji_id)
        )

    async def reaction_users(
        self,
        channel_id: str,
        message_id: str,
        emoji_type: int,
        emoji_id: str,
        *,
        cookie: str | None = None,
        limit: int | None = None,
    ) -> ReactionUsers:
        """Read one page. QQ accepts limit only for the first page."""
        if limit is not None and (cookie is not None or not 1 <= limit <= 50):
            raise ValueError("A limit of 1–50 is only allowed on the first page")
        return await self._object(
            ReactionUsers,
            "GET",
            _reaction(channel_id, message_id, emoji_type, emoji_id),
            params={"cookie": cookie, "limit": limit},
        )

    async def iter_reaction_users(
        self,
        channel_id: str,
        message_id: str,
        emoji_type: int,
        emoji_id: str,
        *,
        limit: int | None = None,
    ) -> AsyncIterator[User]:
        """Follow QQ's opaque cookie without repeating the page size."""
        cookie = None
        seen: set[str] = set()
        while True:
            page = await self.reaction_users(
                channel_id,
                message_id,
                emoji_type,
                emoji_id,
                cookie=cookie,
                limit=limit if cookie is None else None,
            )
            users = page.get("users", [])
            if not isinstance(users, list) or not all(isinstance(u, dict) for u in users):
                raise ProtocolError("Invalid reaction users")
            for user in users:
                yield user
            if page.get("is_end") is True:
                return
            cookie = page.get("cookie")
            if not isinstance(cookie, str) or not cookie or cookie in seen:
                raise ProtocolError("Missing or repeated reaction cookie")
            seen.add(cookie)

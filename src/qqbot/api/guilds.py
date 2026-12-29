"""Guild, membership, role, permission and moderation APIs."""

from __future__ import annotations

import builtins
from collections.abc import AsyncIterator, Sequence
from typing import Literal, cast

from .._http import Object, segment
from ..errors import ProtocolError
from ..types import (
    APIPermissions,
    Guild,
    GuildMember,
    MessageSettings,
    MutedMembers,
    PermissionDemand,
    RoleMembers,
    RoleResult,
    Roles,
)
from ._base import Resource, iter_cursor


def _guild(guild_id: str) -> str:
    return f"/guilds/{segment(guild_id)}"


def _mute(seconds: int | None, until: int | None) -> Object:
    if (seconds is None) == (until is None):
        raise ValueError("Pass either seconds or until (Unix seconds), use seconds=0 to unmute")
    if until is not None:
        return {"mute_end_timestamp": str(until)}
    return {"mute_seconds": str(seconds)}


def _channel_role(role_id: str, channel_id: str | None) -> Object | None:
    if role_id == "5" and not channel_id:
        raise ValueError("channel_id is required for the channel administrator role")
    return {"channel": {"id": channel_id}} if channel_id is not None else None


class Guilds(Resource):
    async def list(
        self, *, before: str | None = None, after: str | None = None, limit: int | None = None
    ) -> builtins.list[Guild]:
        """List guilds joined by this bot. before and after are mutually exclusive."""
        if before is not None and after is not None:
            raise ValueError("Specify at most one of before and after")
        if limit is not None and not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        result = await self._http.array(
            "/users/@me/guilds",
            key="guilds",
            params={"before": before, "after": after, "limit": limit},
        )
        return cast(builtins.list[Guild], result)

    async def iter_all(self, *, limit: int = 100) -> AsyncIterator[Guild]:
        """Iterate forward, using the last guild ID for pagination."""
        after = None
        seen: set[str] = set()
        while True:
            guilds = await self.list(after=after, limit=limit)
            if not guilds:
                return
            for guild in guilds:
                yield guild
            if len(guilds) < limit:
                return
            after = guilds[-1].get("id")
            if not after or after in seen:
                raise ProtocolError("Missing or repeated guild ID in pagination")
            seen.add(after)

    async def get(self, guild_id: str) -> Guild:
        return await self._object(Guild, "GET", _guild(guild_id))

    async def members(
        self, guild_id: str, *, after: str | None = None, limit: int | None = None
    ) -> builtins.list[GuildMember]:
        """Get one page of members, optionally starting after a user ID."""
        if limit is not None and not 1 <= limit <= 400:
            raise ValueError("limit must be between 1 and 400")
        result = await self._http.array(
            f"{_guild(guild_id)}/members",
            key="members",
            params={"after": after, "limit": limit},
        )
        return cast(builtins.list[GuildMember], result)

    async def iter_members(
        self, guild_id: str, *, limit: int = 400
    ) -> AsyncIterator[GuildMember]:
        after = None
        seen: set[str] = set()
        while True:
            members = await self.members(guild_id, after=after, limit=limit)
            if not members:
                return
            for member in members:
                yield member
            if len(members) < limit:
                return
            after = members[-1].get("user", {}).get("id")
            if not after or after in seen:
                raise ProtocolError("Missing or repeated member ID in pagination")
            seen.add(after)

    async def member(self, guild_id: str, user_id: str) -> GuildMember:
        return await self._object(
            GuildMember, "GET", f"{_guild(guild_id)}/members/{segment(user_id)}"
        )

    async def remove_member(
        self,
        guild_id: str,
        user_id: str,
        *,
        add_blacklist: bool | None = None,
        delete_history_msg_days: Literal[-1, 0, 3, 7, 15, 30] | None = None,
    ) -> None:
        """Kick one member. Deleting message history is opt-in (-1 means all history)."""
        if delete_history_msg_days not in {None, -1, 0, 3, 7, 15, 30}:
            raise ValueError("Unsupported history deletion window")
        await self._http.object(
            "DELETE",
            f"{_guild(guild_id)}/members/{segment(user_id)}",
            json={
                "add_blacklist": add_blacklist,
                "delete_history_msg_days": delete_history_msg_days,
            },
        )

    async def roles(self, guild_id: str) -> Roles:
        return await self._object(Roles, "GET", f"{_guild(guild_id)}/roles")

    async def role_members(
        self,
        guild_id: str,
        role_id: str,
        *,
        start_index: str | None = None,
        limit: int | None = None,
    ) -> RoleMembers:
        if limit is not None and not 1 <= limit <= 400:
            raise ValueError("limit must be between 1 and 400")
        return await self._object(
            RoleMembers,
            "GET",
            f"{_guild(guild_id)}/roles/{segment(role_id)}/members",
            params={"start_index": start_index, "limit": limit},
        )

    def iter_role_members(
        self, guild_id: str, role_id: str, *, limit: int = 400
    ) -> AsyncIterator[GuildMember]:
        """Follow next until '0'. Even a short role member page can have a successor."""
        return iter_cursor(
            lambda cursor: self.role_members(
                guild_id, role_id, start_index=cursor or "0", limit=limit
            ),
            "data",
            GuildMember,
            cursor_key="next",
            end_cursor="0",
        )

    async def create_role(
        self,
        guild_id: str,
        *,
        name: str | None = None,
        color: int | None = None,
        hoist: int | None = None,
    ) -> RoleResult:
        """Create a role. color is an ARGB integer, hoist is 0 or 1."""
        return await self._object(
            RoleResult,
            "POST",
            f"{_guild(guild_id)}/roles",
            body={"name": name, "color": color, "hoist": hoist},
        )

    async def update_role(
        self,
        guild_id: str,
        role_id: str,
        *,
        name: str | None = None,
        color: int | None = None,
        hoist: int | None = None,
    ) -> RoleResult:
        return await self._object(
            RoleResult,
            "PATCH",
            f"{_guild(guild_id)}/roles/{segment(role_id)}",
            body={"name": name, "color": color, "hoist": hoist},
        )

    async def delete_role(self, guild_id: str, role_id: str) -> None:
        await self._http.object("DELETE", f"{_guild(guild_id)}/roles/{segment(role_id)}")

    async def add_member_role(
        self, guild_id: str, user_id: str, role_id: str, *, channel_id: str | None = None
    ) -> None:
        await self._http.object(
            "PUT",
            f"{_guild(guild_id)}/members/{segment(user_id)}/roles/{segment(role_id)}",
            json=_channel_role(role_id, channel_id),
        )

    async def remove_member_role(
        self, guild_id: str, user_id: str, role_id: str, *, channel_id: str | None = None
    ) -> None:
        await self._http.object(
            "DELETE",
            f"{_guild(guild_id)}/members/{segment(user_id)}/roles/{segment(role_id)}",
            json=_channel_role(role_id, channel_id),
        )

    async def mute(
        self, guild_id: str, *, seconds: int | None = None, until: int | None = None
    ) -> None:
        """Mute the whole guild or unmute with seconds=0."""
        await self._http.object("PATCH", f"{_guild(guild_id)}/mute", json=_mute(seconds, until))

    async def mute_member(
        self,
        guild_id: str,
        user_id: str,
        *,
        seconds: int | None = None,
        until: int | None = None,
    ) -> None:
        await self._http.object(
            "PATCH",
            f"{_guild(guild_id)}/members/{segment(user_id)}/mute",
            json=_mute(seconds, until),
        )

    async def mute_members(
        self,
        guild_id: str,
        user_ids: Sequence[str],
        *,
        seconds: int | None = None,
        until: int | None = None,
    ) -> MutedMembers:
        """Mute specific users, returning QQ's list of successful user IDs."""
        if not user_ids or isinstance(user_ids, (str, bytes)) or not all(user_ids):
            raise ValueError("A non-empty list of user IDs is required")
        return await self._object(
            MutedMembers,
            "PATCH",
            f"{_guild(guild_id)}/mute",
            body={**_mute(seconds, until), "user_ids": list(user_ids)},
        )

    async def message_settings(self, guild_id: str) -> MessageSettings:
        return await self._object(MessageSettings, "GET", f"{_guild(guild_id)}/message/setting")

    async def api_permissions(self, guild_id: str) -> APIPermissions:
        return await self._object(APIPermissions, "GET", f"{_guild(guild_id)}/api_permission")

    async def request_permission(
        self, guild_id: str, channel_id: str, *, method: str, path: str, desc: str
    ) -> PermissionDemand:
        """Send a permission request link. Use a template such as /guilds/{guild_id}."""
        return await self._object(
            PermissionDemand,
            "POST",
            f"{_guild(guild_id)}/api_permission/demand",
            body={
                "channel_id": channel_id,
                "api_identify": {"method": method.upper(), "path": path},
                "desc": desc,
            },
        )

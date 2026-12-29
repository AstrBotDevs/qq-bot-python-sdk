"""QQ group moderation and join policies. Guild administration is separate."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from typing import Literal

from .._http import Object, segment
from ..types import (
    Announcement,
    AnnouncementsPage,
    ApprovalStrategy,
    BlacklistPage,
    BlacklistResult,
    BlacklistUser,
    GroupAction,
    GroupBotState,
    GroupInfo,
    GroupMember,
    JoinRequest,
    JoinRequestsPage,
    MembersPage,
    MuteChange,
    MuteSettings,
    Operation,
    RemovalResult,
    StrategiesPage,
    Switch,
)
from ._base import Resource, batch, iter_cursor, page_query


def _group(group_openid: str) -> str:
    return f"/v2/groups/{segment(group_openid)}"


class Groups(Resource):
    async def get(self, group_openid: str) -> GroupInfo:
        """Read group name, size, owner and cross-application ID."""
        return await self._object(GroupInfo, "GET", f"{_group(group_openid)}/info")

    async def bot_state(self, group_openid: str) -> GroupBotState:
        """Read the bot's role, permissions and group-specific preferences."""
        return await self._object(GroupBotState, "GET", f"{_group(group_openid)}/bot_state")

    async def announcements(
        self, group_openid: str, *, cursor: str | None = None, limit: int | None = None
    ) -> AnnouncementsPage:
        return await self._object(
            AnnouncementsPage,
            "GET",
            f"{_group(group_openid)}/announces",
            params=page_query(cursor, limit),
        )

    def iter_announcements(
        self, group_openid: str, *, limit: int | None = None
    ) -> AsyncIterator[Announcement]:
        return iter_cursor(
            lambda cursor: self.announcements(group_openid, cursor=cursor, limit=limit),
            "announces",
            Announcement,
        )

    async def members(self, group_openid: str, *, cursor: str | None = None) -> MembersPage:
        """Read one page of group members. QQ chooses the page size."""
        return await self._object(
            MembersPage, "GET", f"{_group(group_openid)}/members", params={"cursor": cursor}
        )

    def iter_members(self, group_openid: str) -> AsyncIterator[GroupMember]:
        """Iterate through all pages of members with opaque cursors."""
        return iter_cursor(
            lambda c: self.members(group_openid, cursor=c), "members", GroupMember
        )

    async def member(self, group_openid: str, member_openid: str) -> GroupMember:
        return await self._object(
            GroupMember, "GET", f"{_group(group_openid)}/members/{segment(member_openid)}"
        )

    async def remove_members(
        self, group_openid: str, member_openids: Sequence[str]
    ) -> RemovalResult:
        """Remove at most 20 members. The caller must have the remove_member permission."""
        return await self._object(
            RemovalResult,
            "POST",
            f"{_group(group_openid)}/batch_remove_members",
            body={"member_openids": batch(member_openids, 20)},
        )

    async def join_requests(
        self, group_openid: str, *, cursor: str | None = None, limit: int | None = None
    ) -> JoinRequestsPage:
        return await self._object(
            JoinRequestsPage,
            "GET",
            f"{_group(group_openid)}/join_request_list",
            params=page_query(cursor, limit),
        )

    def iter_join_requests(
        self, group_openid: str, *, limit: int | None = None
    ) -> AsyncIterator[JoinRequest]:
        return iter_cursor(
            lambda cursor: self.join_requests(group_openid, cursor=cursor, limit=limit),
            "list",
            JoinRequest,
        )

    async def review_join_request(
        self,
        group_openid: str,
        member_openid: str,
        op: Literal["approve", "decline"],
        *,
        join_request_id: str | None = None,
        reject_reason: str | None = None,
        add_to_member_blacklist: bool | None = None,
    ) -> None:
        """Approve or decline a request. Use the ID provided by the join event or list."""
        if op not in {"approve", "decline"}:
            raise ValueError("op must be approve or decline")
        if op == "approve" and (reject_reason or add_to_member_blacklist):
            raise ValueError(
                "Only declined requests can have a rejection reason or blacklist action"
            )
        await self._http.object(
            "POST",
            f"{_group(group_openid)}/approval_join_request/{segment(member_openid)}",
            json={
                "op": op,
                "join_request_id": join_request_id,
                "reject_reason": reject_reason,
                "add_to_member_blacklist": add_to_member_blacklist,
            },
        )

    async def blacklist(
        self, group_openid: str, *, cursor: str | None = None, limit: int | None = None
    ) -> BlacklistPage:
        return await self._object(
            BlacklistPage,
            "GET",
            f"{_group(group_openid)}/member_blacklist",
            params=page_query(cursor, limit, 100),
        )

    def iter_blacklist(
        self, group_openid: str, *, limit: int | None = None
    ) -> AsyncIterator[BlacklistUser]:
        return iter_cursor(
            lambda cursor: self.blacklist(group_openid, cursor=cursor, limit=limit),
            "users",
            BlacklistUser,
        )

    async def update_blacklist(
        self, group_openid: str, op: Operation, member_openids: Sequence[str]
    ) -> BlacklistResult:
        """Change up to 20 entries. Inspect fail_openids for partial failures."""
        return await self._object(
            BlacklistResult,
            "POST",
            f"{_group(group_openid)}/member_blacklist",
            body={"op": op, "member_openids": batch(member_openids, 20)},
        )

    async def mute_settings(self, group_openid: str) -> MuteSettings:
        """Return global rules and individual member restrictions."""
        return await self._object(
            MuteSettings, "GET", f"{_group(group_openid)}/restrict_chat_setting"
        )

    async def update_mutes(self, group_openid: str, members: Sequence[MuteChange]) -> None:
        """Apply 1–20 member changes. Expiry timestamps use RFC 3339."""
        await self._http.object(
            "POST",
            f"{_group(group_openid)}/restrict_chat_setting",
            json={"members": batch(members, 20)},
        )


_STRATEGIES = "/v2/groups/join_approval_strategy"


def _group_ids(group_openids: Sequence[str] | None, group_ids: Sequence[int] | None) -> Object:
    if (group_openids is None) == (group_ids is None):
        raise ValueError("Specify exactly one of group_openids and group_ids")
    if group_openids is not None:
        return {"group_openids": batch(group_openids, 100)}
    return {"group_ids": batch(group_ids or [], 100)}


class Strategies(Resource):
    """Automatic join approval strategies shared across QQ groups."""

    async def list(
        self, *, cursor: str | None = None, limit: int | None = None
    ) -> StrategiesPage:
        return await self._object(
            StrategiesPage, "GET", _STRATEGIES, params=page_query(cursor, limit)
        )

    def iter_all(self, *, limit: int | None = None) -> AsyncIterator[ApprovalStrategy]:
        return iter_cursor(
            lambda cursor: self.list(cursor=cursor, limit=limit), "strategies", ApprovalStrategy
        )

    async def create(
        self,
        *,
        group_openids: Sequence[str] | None = None,
        group_ids: Sequence[int] | None = None,
        is_enable: Switch | None = None,
        expire_at: str | None = None,
        remark: str | None = None,
    ) -> ApprovalStrategy:
        """Associate up to 100 groups using either OpenIDs or numeric group IDs."""
        return await self._object(
            ApprovalStrategy,
            "POST",
            _STRATEGIES,
            body={
                **_group_ids(group_openids, group_ids),
                "is_enable": is_enable,
                "expire_at": expire_at,
                "remark": remark,
            },
        )

    async def update(
        self,
        strategy_id: str,
        *,
        is_enable: Switch | None = None,
        expire_at: str | None = None,
        group_action: GroupAction | None = None,
        remark: str | None = None,
    ) -> ApprovalStrategy:
        """Change state, expiry, group associations or remark."""
        if group_action is not None:
            _group_ids(group_action.get("group_openids"), group_action.get("group_ids"))
        return await self._object(
            ApprovalStrategy,
            "PATCH",
            f"{_STRATEGIES}/{segment(strategy_id)}",
            body={
                "is_enable": is_enable,
                "expire_at": expire_at,
                "group_action": group_action,
                "remark": remark,
            },
        )

    async def delete(self, strategy_id: str) -> None:
        await self._http.object("DELETE", f"{_STRATEGIES}/{segment(strategy_id)}")

    async def execute(self, strategy_id: str) -> None:
        """Start an asynchronous scan of outstanding requests across associated groups."""
        await self._http.object(
            "POST", f"{_STRATEGIES}/{segment(strategy_id)}/execute", json={}
        )

    async def update_whitelist(
        self, strategy_id: str, op: Operation, whitelist_users: Sequence[str]
    ) -> ApprovalStrategy:
        """Add/remove up to 10,000 QQ numbers represented as strings."""
        users = batch(whitelist_users, 10000)
        if not all(isinstance(user, str) and user for user in users):
            raise ValueError("QQ numbers must be non-empty strings")
        return await self._object(
            ApprovalStrategy,
            "POST",
            f"{_STRATEGIES}/{segment(strategy_id)}/whitelist_users",
            body={"op": op, "whitelist_users": users},
        )

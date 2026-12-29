"""Bot identity, gateway discovery, interaction callbacks, menus and command panels."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence

from .._http import Object, segment
from ..types import (
    BotGatewayInfo,
    GatewayInfo,
    InteractionCode,
    MenuConfig,
    MenuResult,
    Operation,
    Panel,
    PanelID,
    PanelRecord,
    PanelsPage,
    Scope,
    ShareLink,
    TargetType,
    User,
    Version,
)
from ._base import Resource, batch, iter_cursor, page_query


class Users(Resource):
    async def me(self) -> User:
        """Get the authenticated bot's profile."""
        return await self._object(User, "GET", "/users/@me")

    async def get(self, user_openid: str) -> User:
        """Get a friend's nickname, avatar, union identity and messaging preference."""
        return await self._object(User, "GET", f"/v2/users/{segment(user_openid)}/info")

    async def share_link(self, callback_data: str | None = None) -> ShareLink:
        """Generate a bot invitation. QQ echoes callback_data when the user adds the bot."""
        if callback_data is not None and len(callback_data) > 32:
            raise ValueError("callback_data must be at most 32 characters")
        return await self._object(
            ShareLink, "POST", "/v2/generate_url_link", body={"callback_data": callback_data}
        )


class Gateway(Resource):
    async def get(self) -> GatewayInfo:
        """Discover the general-purpose WebSocket endpoint."""
        return await self._object(GatewayInfo, "GET", "/gateway")

    async def bot(self) -> BotGatewayInfo:
        """Discover the WebSocket endpoint, shard count and session-start limits."""
        return await self._object(BotGatewayInfo, "GET", "/gateway/bot")


class Interactions(Resource):
    async def ack(self, interaction_id: str, code: int = InteractionCode.SUCCESS) -> None:
        """Acknowledge a button or command using d.id, not the outer event ID."""
        if code not in range(6):
            raise ValueError("Invalid interaction result code")
        await self._http.object(
            "PUT", f"/interactions/{segment(interaction_id)}", json={"code": code}
        )


class Menu(Resource):
    async def get(self) -> MenuResult:
        """Read the global C2C menu configuration."""
        return await self._object(MenuResult, "GET", "/v2/menu")

    async def update(self, menu: MenuConfig) -> Version:
        """Replace the entire global menu and return the new version."""
        if len(menu["items"]) > 10:
            raise ValueError("A menu can contain at most 10 items")
        if any(len(item.get("sub_menu_items", [])) > 5 for item in menu["items"]):
            raise ValueError("A submenu can contain at most 5 items")
        return await self._object(Version, "PUT", "/v2/menu", body={"menu": menu})


def _targets(user_openids: Sequence[str] | None, group_openids: Sequence[str] | None) -> Object:
    if (user_openids is None) == (group_openids is None):
        raise ValueError("Specify exactly one of user_openids and group_openids")
    if user_openids is not None:
        return {"user_openids": batch(user_openids, 20)}
    return {"group_openids": batch(group_openids or [], 20)}


class Panels(Resource):
    async def list(
        self, scope: Scope, *, cursor: str | None = None, limit: int | None = None
    ) -> PanelsPage:
        """List command panels for one scene."""
        page = await self._object(
            PanelsPage,
            "GET",
            "/v2/panels",
            params={"scope": scope, **page_query(cursor, limit)},
        )

        # Empty production responses may only contain {"is_end": true}.
        if page.get("is_end") is True:
            page.setdefault("records", [])
        return page

    def iter_all(self, scope: Scope, *, limit: int | None = None) -> AsyncIterator[PanelRecord]:
        """Walk all command panels, requesting the next page only when needed."""
        return iter_cursor(
            lambda cursor: self.list(scope, cursor=cursor, limit=limit), "records", PanelRecord
        )

    async def get(self, panel_id: str) -> PanelRecord:
        return await self._object(PanelRecord, "GET", f"/v2/panels/{segment(panel_id)}")

    async def create(
        self,
        scope: Scope,
        panel: Panel,
        *,
        target_type: TargetType = "all",
        user_openids: Sequence[str] | None = None,
        group_openids: Sequence[str] | None = None,
    ) -> PanelID:
        """Create a global or targeted panel. DM and channel panels must be global."""
        if len(panel["items"]) > 20:
            raise ValueError("A panel can contain at most 20 items")
        body: Object = {"scope": scope, "panel": panel, "target_type": target_type}
        if target_type == "specific":
            targets = _targets(user_openids, group_openids)
            if not (
                (scope == "c2c" and user_openids is not None)
                or (scope == "group" and group_openids is not None)
            ):
                raise ValueError("Panel target type does not match scope")
            body.update(targets)
        elif target_type != "all" or user_openids is not None or group_openids is not None:
            raise ValueError("A global panel cannot have specific targets")
        return await self._object(PanelID, "POST", "/v2/panels", body=body)

    async def update(self, panel_id: str, panel: Panel) -> Version:
        """Replace panel contents without changing existing targets."""
        if len(panel["items"]) > 20:
            raise ValueError("A panel can contain at most 20 items")
        return await self._object(
            Version, "PUT", f"/v2/panels/{segment(panel_id)}", body={"panel": panel}
        )

    async def update_targets(
        self,
        panel_id: str,
        op: Operation,
        *,
        user_openids: Sequence[str] | None = None,
        group_openids: Sequence[str] | None = None,
    ) -> None:
        """Add or remove up to 20 users or groups in a single operation."""
        await self._http.object(
            "PUT",
            f"/v2/panels/{segment(panel_id)}/target",
            json={"op": op, **_targets(user_openids, group_openids)},
        )

    async def delete(self, panel_id: str) -> None:
        await self._http.object("DELETE", f"/v2/panels/{segment(panel_id)}")

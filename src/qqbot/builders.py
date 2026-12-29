"""Small, composable builders for the most nested QQ payloads."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal
from urllib.parse import urlsplit

from .types import Button, ButtonModal, ButtonPermission, Card, Keyboard


def button(
    label: str,
    data: str,
    *,
    action: Literal["callback", "command", "link"] = "callback",
    id: str | None = None,
    style: int = 1,
    permission: ButtonPermission | None = None,
    enter: bool | None = None,
    reply: bool | None = None,
    anchor: Literal[1] | None = None,
    group_id: str | None = None,
    modal: ButtonModal | None = None,
    unsupport_tips: str = "请升级 QQ 后重试",
    visited_label: str | None = None,
) -> Button:
    """Build a callback, command or link button. Default permission allows everyone."""
    if not 1 <= len(label) <= 10:
        raise ValueError("Button labels must contain 1–10 characters")
    if not data:
        raise ValueError("A button requires data")
    if action not in ("link", "callback", "command"):
        raise ValueError("Unknown button action")
    if action != "command" and any(v is not None for v in (enter, reply, anchor)):
        raise ValueError("enter, reply and anchor only apply to command buttons")
    if anchor is not None and (anchor != 1 or enter is not None):
        raise ValueError("Only anchor=1 is supported and replaces enter")
    if group_id is not None and (action != "callback" or not group_id):
        raise ValueError("group_id must be non-empty and requires a callback button")
    if permission is None:
        permission = {"type": 2}
    access = permission.get("type")
    if type(access) is not int or access not in range(4):
        raise ValueError("Unknown button permission type")
    if access == 0 and not permission.get("specify_user_ids"):
        raise ValueError("User-specific buttons require specify_user_ids")
    if access == 3 and not permission.get("specify_role_ids"):
        raise ValueError("Role-specific buttons require specify_role_ids")
    if modal is not None and (
        not 1 <= len(modal.get("content", "")) <= 40
        or len(modal.get("confirm_text", "")) > 4
        or len(modal.get("cancel_text", "")) > 4
    ):
        raise ValueError("Confirmation text must be 1–40 characters and labels up to 4")
    kind = {"link": 0, "callback": 1, "command": 2}[action]
    result: Button = {
        "render_data": {
            "label": label,
            "style": style,
            "visited_label": label if visited_label is None else visited_label,
        },
        "action": {
            "type": kind,
            "data": data,
            "permission": permission,
            "unsupport_tips": unsupport_tips,
        },
    }
    if id is not None:
        result["id"] = id
    if enter is not None:
        result["action"]["enter"] = enter
    if reply is not None:
        result["action"]["reply"] = reply
    if anchor is not None:
        result["action"]["anchor"] = anchor
    if group_id is not None:
        result["group_id"] = group_id
    if modal is not None:
        result["action"]["modal"] = modal
    return result


def keyboard(*rows: Sequence[Button]) -> Keyboard:
    """Build a custom keyboard with up to five rows of five buttons."""
    if not 1 <= len(rows) <= 5 or any(not 1 <= len(row) <= 5 for row in rows):
        raise ValueError("Expected 1–5 rows of 1–5 buttons")
    ids = [item["id"] for row in rows for item in row if "id" in item]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate button ID")
    return {"content": {"rows": [{"buttons": list(row)} for row in rows]}}


def article_card(title: str, description: str, *, url: str, pic_url: str) -> Card:
    """Create a QQ tuwen card with two validated HTTPS URLs."""
    if not 1 <= len(title) <= 50 or not 1 <= len(description) <= 200:
        raise ValueError("Expected 1–50 title and 1–200 description characters")
    for link in (url, pic_url):
        parsed = urlsplit(link)
        if parsed.scheme != "https" or not parsed.hostname or len(link) > 1024:
            raise ValueError("Card links must be HTTPS URLs up to 1024 characters")
    return {
        "type": "tuwen",
        "content": {
            "title": title,
            "description": description,
            "url": url,
            "pic_url": pic_url,
        },
    }

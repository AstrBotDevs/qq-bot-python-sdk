"""Small, composable builders for the most nested QQ payloads."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal
from urllib.parse import urlsplit

from .types import Button, ButtonPermission, Card, Keyboard


def button(
    label: str,
    data: str,
    *,
    action: Literal["callback", "command", "link"] = "callback",
    id: str | None = None,
    style: int = 1,
    permission: ButtonPermission | None = None,
    enter: bool | None = None,
    visited_label: str | None = None,
) -> Button:
    """Build a callback, command or link button. Default permission allows everyone."""
    if not 1 <= len(label) <= 10:
        raise ValueError("Button labels must contain 1–10 characters")
    if not data:
        raise ValueError("A button requires data")
    if enter is not None and action != "command":
        raise ValueError("enter only applies to command buttons")
    kind = {"link": 0, "callback": 1, "command": 2}[action]
    result: Button = {
        "render_data": {"label": label, "style": style},
        "action": {"type": kind, "data": data, "permission": permission or {"type": 2}},
    }
    if id is not None:
        result["id"] = id
    if enter is not None:
        result["action"]["enter"] = enter
    if visited_label is not None:
        result["render_data"]["visited_label"] = visited_label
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

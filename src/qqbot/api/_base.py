"""Common helpers for typed OpenAPI resources."""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from typing import Any, TypeVar, cast

from .._http import HTTP, Payload
from ..errors import ProtocolError

_T = TypeVar("_T")


class Resource:
    def __init__(self, http: HTTP) -> None:
        self._http = http

    async def _object(
        self,
        schema: type[_T],
        method: str,
        path: str,
        *,
        params: Payload | None = None,
        body: Payload | None = None,
        file_image: bytes | None = None,
    ) -> _T:
        """Preserve new QQ fields. The schema provides editor types, not runtime coercion."""
        result = await self._http.object(
            method, path, params=params, json=body, file_image=file_image
        )
        return cast(_T, result)


def batch(values: Sequence[_T], maximum: int) -> list[_T]:
    if isinstance(values, (str, bytes)) or not 1 <= len(values) <= maximum:
        raise ValueError(f"Expected between 1 and {maximum} items")
    return list(values)


def page_query(cursor: str | None, limit: int | None, maximum: int = 50) -> dict[str, Any]:
    if limit is not None and not 1 <= limit <= maximum:
        raise ValueError(f"limit must be between 1 and {maximum}")
    return {"cursor": cursor, "limit": limit}


async def iter_cursor(
    fetch: Callable[[str | None], Awaitable[Payload]],
    key: str,
    schema: type[_T],
) -> AsyncIterator[_T]:
    """Follow opaque cursors, even through empty pages. Reject pagination loops."""
    cursor: str | None = None
    seen: set[str] = set()
    while True:
        page = await fetch(cursor)
        items = page.get(key)
        if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
            raise ProtocolError(f"Invalid {key} page")
        for item in items:
            yield cast(_T, item)
        value = page.get("next_cursor")
        if not value or page.get("is_end") is True:
            return
        if not isinstance(value, str) or value in seen:
            raise ProtocolError("Invalid or repeated cursor")
        seen.add(value)
        cursor = value

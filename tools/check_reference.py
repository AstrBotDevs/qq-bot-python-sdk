"""Manually audit QQ's published HTTP routes and event bits. No credentials needed."""

from __future__ import annotations

import asyncio
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import aiohttp

from qqbot import EventType

BASE = "https://bot.q.qq.com/wiki/develop/api-v2/"
REFERENCE = Path(__file__).resolve().parents[1] / "docs" / "api.md"
BUNDLE = re.compile(
    r"https://qq-ai\.cdn-go\.cn/web/bot-docs/-/v[\d.]+/assets/js/app\.[a-f0-9]+\.js"
)
DOCUMENT = re.compile(r"/develop/api-v2/([a-zA-Z0-9_/-]+(?:\.[a-z]+)?\.html)")
METHOD = r"(?:GET|POST|PUT|DELETE|PATCH)"
ROUTE = re.compile(rf"\b{METHOD} /[a-zA-Z0-9_@.{{}}/-]+")
DATE = "20261225"
INTENT = re.compile(r"([A-Z][A-Z_0-9]*)\s*\(1\s*<<\s*(\d+)\)")


class Content(HTMLParser):
    """Extract the main VuePress article, preserving HTTP samples and table rows."""

    def __init__(self, source: str) -> None:
        super().__init__()
        self.depth = 0
        self.fragments: list[str] = []
        self.feed(source)
        self.close()
        self.text = "".join(self.fragments).strip()
        if not self.text:
            raise ValueError("The QQ documentation layout changed, missing article")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "div":
            classes = dict(attrs).get("class") or ""
            if self.depth or "theme-default-content" in classes.split():
                self.depth += 1

    def handle_endtag(self, tag: str) -> None:
        if not self.depth:
            return
        if tag == "div":
            self.depth -= 1
        if tag in ("td", "th"):
            self.fragments.append("|")
        if tag in ("tr", "p", "li", "pre", "div", "h1", "h2", "h3"):
            self.fragments.append("\n")

    def handle_data(self, data: str) -> None:
        if self.depth:
            self.fragments.append(data)


def inventory(pages: dict[str, str]) -> tuple[set[str], dict[str, int]]:
    routes: set[str] = set()
    events: dict[str, int] = {}
    for name, text in pages.items():
        title = text.splitlines()[0]
        if "已下线" in title or "废弃" in title or name == "changelog.html":
            continue
        if name.startswith("autogen/api/"):
            verb = re.search(rf"HTTP Method\s*\|\s*({METHOD})", text)
            path = re.search(r"HTTP URL\s*\|\s*(/[^|\s?]+)", text)
            if not verb or not path:
                raise ValueError(f"Unrecognized HTTP definition in {name}")
            routes.add(f"{verb[1]} {path[1]}")
        elif name.startswith("autogen/event/"):
            event = re.search(r"事件名\s*\|\s*([A-Z0-9_]+)", text)
            intent = INTENT.search(text)
            if not event or not intent:
                raise ValueError(f"Unrecognized event definition in {name}")
            events[event[1]] = 1 << int(intent[2])
        elif name.startswith(("server-inter/", "openapi/")):
            for route in ROUTE.findall(text):
                # Ignore examples with concrete QQ channel / message numbers.
                if not re.search(r"/\d{4,}", route):
                    routes.add(route)
    bit: int | None = None
    for line in pages["dev-prepare/event-emit/payload.html"].splitlines():
        if intent := INTENT.match(line.strip()):
            bit = 1 << int(intent[2])
        elif (
            bit is not None
            and (match := re.match(r"\s*-\s*([A-Z0-9_]+)", line))
            and events.setdefault(match[1], bit) != bit
        ):
            raise ValueError(f"Inconsistent intent for {match[1]}")
    return routes, events


async def fetch(session: aiohttp.ClientSession, url: str) -> str:
    async with session.get(url, allow_redirects=False) as response:
        if response.status != 200:
            raise ValueError(f"HTTP {response.status} for {url}")
        return await response.text(encoding="utf-8")


async def read_reference() -> dict[str, str]:
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(limit=4),
        timeout=aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=30),
        trust_env=True,
    ) as session:
        index = await fetch(session, BASE)
        script = BUNDLE.search(index)
        if not script:
            raise ValueError("Could not locate the official QQ documentation bundle")
        # Only inspect literal page paths in the bundle. Never execute downloaded JS.
        navigation = await fetch(session, script[0])
        paths = sorted(set(DOCUMENT.findall(navigation)))
        if not paths or "autogen/index.html" not in paths:
            raise ValueError("Could not enumerate the QQ API v2 documentation")
        pages: dict[str, str] = {}

        async def read(path: str) -> None:
            url = BASE + path
            pages[path] = Content(await fetch(session, url)).text

        async with asyncio.TaskGroup() as group:
            for path in paths:
                group.create_task(read(path))
        return pages


def report(pages: dict[str, str]) -> int:
    routes, events = inventory(pages)
    reference = REFERENCE.read_text(encoding="utf-8").split("## 兼容能力")[0]
    documented = set(re.findall(rf"\x60({METHOD} /[^\x60]+)\x60", reference))
    missing = routes - documented
    stale = documented - routes
    mismatched = [
        f"{name} (1 << {bit.bit_length() - 1})"
        for name, bit in events.items()
        if name not in EventType.__members__ or EventType[name].intent != bit
    ]
    changes = re.search(r"\b20\d{6}\b", pages["changelog.html"])
    latest = changes[0] if changes else "unknown"
    print(f"{len(pages)} pages, {len(routes)} HTTP routes, {len(events)} event bits checked")
    for label, findings in [
        ("Missing HTTP route", missing),
        ("Unmatched SDK route", stale),
        ("Missing or changed event", mismatched),
    ]:
        for item in sorted(findings):
            print(f"{label}: {item}")
    if latest != DATE:
        print(f"Review QQ's changelog ({latest}) before updating DATE ({DATE})")
    return int(bool(missing or stale or mismatched or latest != DATE))


if __name__ == "__main__":
    sys.exit(report(asyncio.run(read_reference())))

"""Opt-in read-only connectivity checks. No messages are sent, no settings changed."""

import argparse
import asyncio
import os
import sys
from collections.abc import Awaitable, Callable
from getpass import getpass

import aiohttp

from qqbot import APIError, Client, Event, EventType, Intents, QQError, WebSocketOptions


async def check(
    app_id: str,
    secret: str,
    *,
    extended: bool,
    websocket: bool,
    trust_env: bool,
) -> int:
    failed = False
    async with (
        aiohttp.ClientSession(trust_env=trust_env) as session,
        Client(app_id, secret, session=session, max_retries=0) as bot,
    ):
        try:
            await bot.get_access_token()
            print("OK  access_token")
        except QQError as exc:
            print(f"FAIL  access_token ({type(exc).__name__})")
            return 1
        checks: dict[str, Callable[[], Awaitable[object]]] = {
            "users.me": bot.users.me,
            "gateway.get": bot.gateway.get,
        }
        if extended:
            checks.update(
                {
                    "gateway.bot": bot.gateway.bot,
                    "guilds.list": bot.guilds.list,
                    "menu.get": bot.menu.get,
                    "panels.list": lambda: bot.panels.list("c2c"),
                    "images.list": bot.images.list,
                }
            )
        for name, call in checks.items():
            try:
                await call()
                print(f"OK  {name}")
            except APIError as exc:
                failed = True
                print(f"FAIL  {name} (HTTP {exc.status}, code={exc.code})")
            except QQError as exc:
                failed = True
                print(f"FAIL  {name} ({type(exc).__name__})")
        if websocket:

            @bot.on(EventType.READY)
            async def connected(_: Event) -> None:
                if bot.websocket.ready:
                    print("OK  WebSocket READY")
                    bot.stop()

            try:
                async with asyncio.timeout(60):
                    await bot.start(
                        Intents.GROUP_AND_C2C_EVENT,
                        options=WebSocketOptions(max_reconnects=0),
                    )
            except (QQError, TimeoutError) as exc:
                failed = True
                print(f"FAIL  WebSocket ({type(exc).__name__})")
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--extended", action="store_true", help="also read guilds, menu and assets"
    )
    parser.add_argument(
        "--websocket", action="store_true", help="connect until READY, then close"
    )
    parser.add_argument(
        "--trust-env", action="store_true", help="use trusted aiohttp proxy settings"
    )
    args = parser.parse_args()
    app_id = os.getenv("QQ_APP_ID")
    if not app_id:
        parser.error("Set QQ_APP_ID first")
    secret = os.getenv("QQ_APP_SECRET")
    if not secret:
        if not sys.stdin.isatty():
            parser.error("Set QQ_APP_SECRET or run interactively")
        secret = getpass("QQ AppSecret (hidden) ")
    sys.exit(asyncio.run(check(app_id, secret, **vars(args))))

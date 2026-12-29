"""Run with uv run --env-file .env examples/echo.py. Send /ping to the bot."""

import asyncio
import os

from qqbot import Client, Event, EventType, GroupMessage, Intents, Message


async def main() -> None:
    async with Client(os.environ["QQ_APP_ID"], os.environ["QQ_APP_SECRET"]) as bot:

        @bot.on(EventType.READY)
        async def ready(event: Event) -> None:
            print("已连接 QQ，可以发送 /ping")

        @bot.on_message
        async def ping(message: Message) -> None:
            if isinstance(message, GroupMessage) and not message.mentioned:
                return
            if message.content.strip().split()[-1:] == ["/ping"]:
                await message.reply("pong")

        await bot.start(Intents.GROUP_AND_C2C_EVENT)


if __name__ == "__main__":
    asyncio.run(main())

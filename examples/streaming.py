"""Run with uv run --env-file .env examples/streaming.py. Send /stream in C2C."""

import asyncio
import os

from qqbot import C2CMessage, Client, EventType


async def respond(message: C2CMessage) -> None:
    if message.content.strip() != "/stream":
        return
    async with message.stream(content_type="text") as stream:
        await stream.write("第一段。")
        # In a real application, buffer model tokens and pace outgoing chunks.
        await asyncio.sleep(1)
        await stream.finish("第二段。", suggest_prompt=["展开第一段", "总结一下"])


async def main() -> None:
    async with Client(os.environ["QQ_APP_ID"], os.environ["QQ_APP_SECRET"]) as bot:
        bot.on(EventType.C2C_MESSAGE_CREATE)(respond)
        await bot.start(EventType.C2C_MESSAGE_CREATE.intent)


if __name__ == "__main__":
    asyncio.run(main())

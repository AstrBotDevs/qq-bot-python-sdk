"""Expose POST /qq/callback through an HTTPS reverse proxy on a QQ-supported port."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from contextlib import suppress

from aiohttp import web

from qqbot import Client, GroupMessage, Message, QQError, Webhook


def create_app(bot: Client) -> web.Application:
    """This example owns the client and closes it during application shutdown."""
    app = web.Application()
    webhook = Webhook(bot)
    app.router.add_post("/qq/callback", webhook.aiohttp_handler)
    queue: asyncio.Queue[Message] = asyncio.Queue(maxsize=256)

    @bot.on_message
    async def enqueue(message: Message) -> None:
        if isinstance(message, GroupMessage) and not message.mentioned:
            return
        if message.content.strip().split()[-1:] == ["/ping"]:
            # If the queue is full, allow QQ to retry by propagating QueueFull.
            queue.put_nowait(message)

    async def process() -> None:
        while True:
            message = await queue.get()
            try:
                await message.reply("pong")
            except QQError as exc:
                logging.error("Reply failed (%s)", type(exc).__name__)
            finally:
                queue.task_done()

    async def lifespan(_: web.Application) -> AsyncIterator[None]:
        async with bot:
            worker = asyncio.create_task(process())
            try:
                yield
            finally:
                with suppress(TimeoutError):
                    await asyncio.wait_for(queue.join(), 10)
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker

    app.cleanup_ctx.append(lifespan)
    return app


if __name__ == "__main__":
    client = Client(os.environ["QQ_APP_ID"], os.environ["QQ_APP_SECRET"])
    web.run_app(create_app(client), host="127.0.0.1", port=8080)

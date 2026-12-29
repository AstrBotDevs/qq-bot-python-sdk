# qq-bot-python-sdk

基于 asyncio 的 QQ 机器人 Python SDK。项目用 uv 管理，要求 Python 3.11 及以上。安装包名为 `qq-bot-python-sdk`，导入名为 `qqbot`。运行时依赖 aiohttp、cryptography 和 yarl，不依赖 qq-botpy 或 AstrBot。

[接口对照表](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/api.md) · [开发指南](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/guide.md) · [事件与订阅位](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/events.md) · [AstrBot 迁移与扫码](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/astrbot.md) · [验证范围](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/verification.md)

## 安装

```bash
python -m pip install qq-bot-python-sdk
```

使用 uv 的项目可以执行 `uv add qq-bot-python-sdk`。需要在终端显示注册二维码时，安装 `"qq-bot-python-sdk[qr]"`。

## 跑起第一个机器人

要运行仓库中的示例，先克隆仓库并在项目根目录执行以下命令。已有机器人的开发者可以直接使用 AppID 和 AppSecret。

```bash
uv sync --locked
cp -n .env.example .env
```

在本机 `.env` 中填写 `QQ_APP_ID` 和 `QQ_APP_SECRET`。请勿将文件纳入版本控制。

如果还没有机器人，可以跳过创建 `.env` 的步骤，使用和 AstrBot 相同的扫码流程。它会显示终端二维码，手机 QQ 确认后将凭证保存到新建的 `.env`。已有同名文件时会退出。

```bash
uv run --locked --extra qr examples/register_bot.py
```

先做只读检查，再启动 WebSocket 示例。向机器人私聊发送 `/ping`，或在群内 @机器人并发送 `/ping`。需要在 QQ 开放平台开通对应场景和事件权限。

```bash
uv run --locked --env-file .env tools/live_check.py
uv run --locked --env-file .env examples/echo.py
```

在另一个 uv 项目引用本地源码时，假设两个项目位于同一目录下，可以执行以下命令。

```bash
uv add --editable ../qq-bot-python-sdk
```

## 写一个处理器

```python
import asyncio
import os

from qqbot import C2CMessage, Client, EventType


async def main() -> None:
    async with Client(os.environ["QQ_APP_ID"], os.environ["QQ_APP_SECRET"]) as bot:

        @bot.on(EventType.C2C_MESSAGE_CREATE)
        async def ping(message: C2CMessage) -> None:
            if message.content.strip() == "/ping":
                await message.reply("pong")

        await bot.start(EventType.C2C_MESSAGE_CREATE.intent)


if __name__ == "__main__":
    asyncio.run(main())
```

`message.reply()` 自动选择聊天场景，填入被动回复 ID，并按消息分配序号。`@bot.on_message` 可同时处理单聊、群聊、子频道和频道私信。框架已有事件循环时，直接 `await bot.start(...)`。处理器里可调用 `bot.stop()`，客户端由外层异步上下文关闭。

使用 Webhook 时注册同样的处理器，把 `Webhook(bot).aiohttp_handler` 挂在 POST 路由上，由服务端管理客户端生命周期。每个机器人复用一个 Webhook 实例。完整例子见 [webhook_server.py](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/examples/webhook_server.py)。

```bash
uv run --locked --env-file .env examples/webhook_server.py
```

本地监听 `127.0.0.1:8080/qq/callback`。通过反向代理提供公网 HTTPS 地址，在 QQ 开放平台填写该地址并勾选事件。请保留原始请求体和验签头。切换到 Webhook 后关闭同一机器人对应的 WebSocket 消费者，避免重复处理。

## 能力范围

截至 2026-12-29，按 [QQ Bot API v2](https://bot.q.qq.com/wiki/develop/api-v2/) 可核对的服务端文档实现了 **92 个不同的业务 HTTP 路由**。鉴权、扫码的两个接口和一个旧版兼容查询另列。文档覆盖和真实账号联调的范围见 [验证记录](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/verification.md)。

| 需求 | 入口 |
| --- | --- |
| 消息、撤回、引用、输入状态、流式回复、自动建议 | `bot.messages`、`message.reply`、[流式示例](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/examples/streaming.py) |
| 图片、音视频、普通文件、分片和 Markdown 素材 | `bot.files`、`bot.images` |
| 群资料、成员、禁言、黑名单、入群申请与审批策略 | `bot.groups`、`bot.strategies` |
| 频道、子频道、角色、权限、私信、表态、置顶、音频、帖子 | `bot.guilds`、`bot.channels`、`bot.messages` |
| 机器人资料、分享链接、好友、菜单、指令面板和互动 | `bot.users`、`bot.menu`、`bot.panels`、`bot.interactions` |
| 网关发现、分片、重连、恢复 | `bot.gateway`、`bot.websocket`、[连接示例](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/examples/echo.py) |
| Webhook 验签、地址验证、去重 | `Webhook.handle`、`Webhook.asgi`、`Webhook.aiohttp_handler` |
| 扫码创建或绑定、恢复轮询 | `BotRegistration`、[扫码示例](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/examples/register_bot.py) |

HTTP 返回普通字典或列表，使用 `TypedDict` 标注结构，保留服务端新增字段。事件提供属性访问和 `event.raw` 原始载荷。当前版本使用独立的 `qqbot` 命名空间，AstrBot 接入请参考 [迁移说明](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/astrbot.md)。

## 开发与构建

```bash
uv sync --locked --all-extras
uv run --locked --all-extras ruff format --check .
uv run --locked --all-extras ruff check .
uv run --locked --all-extras mypy
uv run --locked --all-extras pytest --cov=qqbot
uv build
```

默认测试使用本地 HTTP 和 WebSocket 服务，无需 QQ 账号。可单独运行 `uv run --locked tools/check_reference.py` 联网核对官方接口及事件订阅位。如何复查灰度、权限与文档更新，见 [维护与验证](https://github.com/AstrBotDevs/qq-bot-python-sdk/blob/main/docs/verification.md)。

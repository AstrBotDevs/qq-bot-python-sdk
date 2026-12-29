# AstrBot 接入和扫码绑定

验证基线为 [AstrBot 3f2a32b](https://github.com/AstrBotDevs/AstrBot/tree/3f2a32be62f463215d4febad175fdb7e4e5e893b)。SDK 运行时与 AstrBot 相互独立。替换适配器时需要改导入、事件注册、请求入口和生命周期，仅更改包名无法直接使用。

## 应用随交付提供的补丁

将 `astrbot-qqbot-3f2a32b.patch`、`qq-bot-python-sdk/` 和 `AstrBot/` 放在同一父目录。补丁基于上述提交生成，包含两个 QQ 官方适配器、扫码入口、相关测试、依赖声明和 `uv.lock`。它使用 `[tool.uv.sources]` 将 SDK 指向 `../qq-bot-python-sdk`，不需要 PyPI 上已有这个项目。

已有 AstrBot 仓库时建议使用干净工作树，并保留原有机器人配置与凭证备份。在刚解压 SDK 的父目录，可执行以下命令创建单独的验证环境。

```bash
git clone https://github.com/AstrBotDevs/AstrBot.git AstrBot
cd AstrBot
git switch --detach 3f2a32be62f463215d4febad175fdb7e4e5e893b
git apply --check ../astrbot-qqbot-3f2a32b.patch
git apply ../astrbot-qqbot-3f2a32b.patch
uv sync --locked
uv run --locked pytest -q tests/test_qqofficial*.py
```

其他提交先运行 `git apply --check`，特别注意上游的适配器或依赖文件是否已变化。补丁适合源码开发。构建独立部署镜像时，应将 SDK 一起放到对应位置，或用经过审核的 wheel 替换本地可编辑依赖并重新锁定。`requirements.txt` 中的版本号也需要配套提供本地 wheel 或私有索引。回退可在无后续改动的工作树中先运行 `git apply --reverse --check ../astrbot-qqbot-3f2a32b.patch`，再执行同命令去掉 `--check` 并重新同步。

补丁针对 AstrBot 源码修改，遵循 [上游 AGPL-3.0 许可证](https://github.com/AstrBotDevs/AstrBot/blob/3f2a32be62f463215d4febad175fdb7e4e5e893b/LICENSE)。原仓库和远端均未修改。移植到其他版本时可以对照 [WebSocket 适配器](https://github.com/AstrBotDevs/AstrBot/blob/3f2a32be62f463215d4febad175fdb7e4e5e893b/astrbot/core/platform/sources/qqofficial/qqofficial_platform_adapter.py)、[Webhook 入口](https://github.com/AstrBotDevs/AstrBot/blob/3f2a32be62f463215d4febad175fdb7e4e5e893b/astrbot/core/platform/sources/qqofficial_webhook/qo_webhook_server.py) 和 [扫码入口](https://github.com/AstrBotDevs/AstrBot/blob/3f2a32be62f463215d4febad175fdb7e4e5e893b/astrbot/core/platform/sources/qqofficial/login_registration.py)。

## 调用迁移

| 旧适配器使用的位置 | 新 SDK |
| --- | --- |
| `from botpy import Client` | `from qqbot import Client`，构造时传 `app_id, secret` |
| 设置 Intents、重写连接和登录逻辑 | `await bot.start(intents, options=...)`，重连状态用 `WebSocketOptions(on_reconnect=...)` |
| 增补 `ConnectionState` 解析器 | `bot.on(EventType.GROUP_MESSAGE_CREATE)(handler)` 等公开处理器 |
| 旧库 `message.Message` | `ChannelMessage` 专指频道消息，`Message` 是所有消息的基类 |
| `post_c2c_message` / `post_group_message` | `bot.messages.send_c2c(user_openid, ...)` / `send_group(group_openid, ...)` |
| `post_message` / `post_dms` | `bot.messages.send_channel` / `send_dm`，不传 QQ 群的 `msg_type` 和 `msg_seq` |
| 私有 Route 查询资料 | `bot.users.get`、`bot.groups.get`、`bot.channels.get`、`bot.guilds.get` |
| 自建上传器 | `bot.files.upload_c2c` / `upload_group`，大文件指定 `path` |
| 将流式参数塞入普通消息 | `bot.messages.send_stream` 发送 `/stream_messages`，分片序号递增，结束时显式收尾 |
| `interaction.data.resolved.button_data` | `interaction.button_data`，其他字段可从 `interaction.resolved` 读取 |
| `on_interaction_result` | `await interaction.ack()`，聊天回复使用 `await interaction.reply(...)` |
| 模拟 WebSocket 解析 Webhook | `await hook.handle(await request.get_data(), request.headers)` |
| 关闭后台连接 | `await bot.close()`，回调中也可先调用 `bot.stop()` |

`qq_official` 和 `qq_official_webhook` 共用同一个事件映射。群消息保留 `member_nickname`、`mentions[].is_you`、`msg_elements` 和 `message_scene`。单聊与群聊的 `sender_avatar`、`union_openid` 和 `message_scene` 可以直接传给 AstrBot。补丁不会移除宿主的根日志处理器。平台插件若直接访问旧的 `get_client().api`，需改用上表中的公开资源入口。

通过 `send_by_session` 延后发送时，频道私信保留虚拟会话的 `guild_id` 和用户的原始消息 ID，使用 `send_dm`。切换到 QQ 单聊后使用 `send_c2c`。与上游一样，会话上下文在进程内保存。重启后需要新的入站消息重建频道私信上下文。

补丁保留了 AstrBot 在明确的回复标识无效、过期时改用主动发送的行为，并将触发条件收紧到特定错误码。拒收、额度耗尽、网络异常不会触发该回退。SDK 本身不会将被动回复自动改成主动消息。若业务禁止主动发送，请在部署前关闭或移除适配器中的这条业务回退。

## 扫码创建或绑定

扫码是独立的 QQ 轻量绑定流程。它不依赖已有的机器人 AccessToken，也不要求客户端自行实现密码学逻辑。QQ 手机端决定可创建或绑定的机器人以及用户授权结果。

```python
from qqbot import BotRegistration, BoundBot


async def bind(show_qr) -> BoundBot:
    async with BotRegistration(interval=2) as registration:
        task = await registration.create()
        show_qr(task.qr_url)
        return await registration.wait(task, timeout=180)
```

`show_qr` 是应用提供的同步展示函数。需要终端版本可直接运行 [register_bot.py](../examples/register_bot.py)。网页面板通常不适合一直保持一个等待请求，可以拆成两次操作。

1. 创建任务使用 `registration.create()`。每个任务独立生成 32 字节随机密钥，向 `https://q.qq.com/lite/create_bind_task` 提交 `key`。仅向当前用户展示 `task.qr_url` 对应的二维码。可用 `source=` 传入经平台认可的渠道标识。
2. 服务端按会话短期保存 `task_id` 与 `bind_key`。下次请求通过 `BindTask(task_id, bind_key)` 恢复，调用 `registration.poll(task)`。轮询接口 `/lite/poll_bind_result` 只需要任务 ID。轮询频率建议每两秒一次。
3. 绑定完成后 SDK 使用 AES-256-GCM 验证并解密 `bot_encrypt_secret`。`result.credentials` 包含 `app_id`、`secret` 和可选 `user_openid`，交给受信任的凭证存储。清理已完成或过期任务，禁止将绑定密钥、链接和明文凭证写入日志。

| 状态 | `BindStatus` | 处理 |
| --- | --- | --- |
| 0 | `NONE` | 等待，继续轮询 |
| 1 | `PENDING` | 等待手机端确认 |
| 2 | `COMPLETED` | 验证成功才读取凭证 |
| 3 | `EXPIRED` | 结束本次任务，需要时创建新二维码 |

`wait` 到时抛出 `TimeoutError`，二维码过期抛出 `RegistrationExpired`，回包不完整或认证标签不匹配会抛出 `RegistrationError`。`poll` 对过期状态直接返回 `BindResult`。请勿在超时后自动循环创建新二维码。扫码接口来自 AstrBot 实际接入流程，协议变化需单独复核。

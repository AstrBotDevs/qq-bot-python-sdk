# 开发指南

从 [README](../README.md) 建立 `Client` 后，可以只调用 HTTP API，也可以注册事件处理器。下文中的 `bot` 表示一个已构造的客户端，带 `await` 的片段放在异步函数中使用。全部业务方法、权限与官方参数页见 [接口对照表](api.md)。

## 客户端和鉴权

```python
import os
from qqbot import Client


async def profile() -> str:
    async with Client(os.environ["QQ_APP_ID"], os.environ["QQ_APP_SECRET"]) as bot:
        user = await bot.users.me()
        return user.get("username", "")
```

一个机器人在一个事件循环内共享同一实例。构造和进入上下文不请求网络。首次调用 API 时使用 `appId` 和 `clientSecret` 换取 AccessToken，按返回的有效期提前刷新，并通过异步锁合并并发刷新。SDK 不安装全局日志处理器，不创建常驻调度器。

- `timeout=30` 是单个 API 请求的超时秒数。`max_retries=2` 控制可重试请求的额外尝试次数。凭证失效后的单次换票单独计算。
- 传入 `session=aiohttp.ClientSession(...)` 时，由调用者关闭会话。默认会话由客户端关闭。并发使用多个机器人时，避免给共享会话预设授权头。
- `base_url` 默认为 `https://api.bot.qq.com`。覆盖它也会改变默认取票地址。可用 `token_url` 单独指定完整取票地址。只有受信任的服务才能接收密钥和令牌。请勿把用户提交的 URL 作为这些参数。
- 响应是可直接序列化的字典或列表。`qqbot.types` 提供请求和响应的 `TypedDict`，服务端可能按权限省略字段。管理、删除等无返回值的方法返回 `None`。
- 接入刚发布的接口可以使用 `await bot.request("GET", "/users/@me")`。路径须以单个 `/` 开头，查询参数用 `params`，请求体用 `json`，其中显式传入的 `None` 会编码为 JSON 的 `null`。查询参数中省略 `None`，布尔值编码为 `true`、`false`。命名方法会编码路径中的 ID，调用者传入原始字符串即可。

## 事件处理

```python
from qqbot import Event, EventType, GroupMessage, Intents


@bot.on(EventType.GROUP_AT_MESSAGE_CREATE)
async def greet(message: GroupMessage) -> None:
    name = message.author.member_nickname or message.author.username
    await message.reply(f"你好，{name or '朋友'}")


@bot.on("*")
async def observe(event: Event) -> None:
    print(event.name, event.sequence)
```

按事件名注册的处理器先执行，再执行 `@bot.on_message`，最后执行 `@bot.on("*")`。每组按注册顺序串行等待。不要在多个处理器中为同一个业务动作重复回复。用 `bot.off(name, handler)` 注销，通用消息处理器的键是 `"message"`。`@bot.on_interaction` 对应 `INTERACTION_CREATE`。

`parse_event(payload)` 可以在单元测试中离线解析，`await bot.dispatch(payload)` 还会绑定客户端并运行已注册的处理器。两者都接受已受信的网关载荷。面向公网的请求须经过 `Webhook` 验签。完整事件、订阅位及 Python 对象见 [事件索引](events.md)。

## 消息、引用和主动发送

| 来源 | 收到的对象 | 发送目标 | 接口 |
| --- | --- | --- | --- |
| QQ 单聊 | `C2CMessage` | `message.sender_id` | `messages.send_c2c` |
| QQ 群聊 | `GroupMessage` | `message.group_openid` | `messages.send_group` |
| 频道子频道 | `ChannelMessage` | `message.channel_id` | `messages.send_channel` |
| 频道私信 | `DirectMessage` | 虚拟私信会话的 `guild_id` | `messages.send_dm` |

```python
await message.reply("收到")
if message.reference_id:
    await message.reply("引用原文", quote=True)
```

`message.id` 来自消息的 `d.id`，用于被动回复的 `msg_id`。`message.event_id` 来自外层 `id`，用于支持 `event_id` 的事件。两者互斥。`message.reference_id` 用于引用这条消息，群和单聊取 `message_scene.ext` 里的 `msg_idx`。`message.message_reference` 则描述它引用的上一条消息。`message.msg_elements` 保留复合消息和引用里的附件与文字。

`GroupMessage.mentioned` 兼顾群 @ 事件和全量事件中 `mentions[].is_you` 的标记。要私聊回复群消息发送者，可用 `await message.reply_privately("已收到", user_openid=...)`。接收者必须是发送者且已加机器人为好友，回复额度和该群消息共享。

```python
# 明确知道来源消息时，复用同一消息的唯一序号。
receipt = await bot.messages.send_group(group_openid, "已完成", msg_id=incoming_id, msg_seq=1)
# 省略 msg_id 和 event_id 会发起主动消息，需要用户和平台允许。
await bot.messages.send_c2c(user_openid, "订阅内容已更新")
```

优先使用事件对象的 `reply`，它为同一条输入消息分配序号。跨进程、重启和多实例应用应在业务侧持久化去重键。主动推送、被动回复的时限和次数由 QQ 控制。拒收、关系失效和达到限额后请停止向该目标发送。

### 键盘和交互

```python
from qqbot import Interaction, button, keyboard

keys = keyboard([button("查看进度", "progress", id="progress")])
await message.reply(markdown="请选择操作", keyboard=keys)


@bot.on_interaction
async def click(event: Interaction) -> None:
    if not event.needs_ack:
        return
    await event.ack()
    if event.type == 11 and event.button_data == "progress":
        await event.reply("任务正在进行")
```

消息按钮和快捷菜单分别是类型 11、12。`ack()` 用 `d.id` 通知 QQ 已处理点击，同一对象的并发确认会合并。`reply()` 使用外层 `event_id` 发送聊天消息。`feature_id`、`feedback_opt`、`checked`、`authorize_data` 对应快捷菜单、反馈和授权信息。改变权限或数据前，业务层还应核对事件操作者与按钮目标。

键盘可以直接传 QQ 的嵌套字典，或用 `keyboard([button(...), ...], [...])` 构造多行。`button` 支持 `callback`、`link` 和 `command`。回调按钮可传 `group_id` 实现同组互斥，传 `modal={"content": "确认继续？"}` 添加二次确认。指令可用 `reply=True` 引用原消息，或用 `anchor=1` 在支持的单聊客户端唤起选图，后者不能再指定 `enter`。省略 `permission` 允许所有人使用按钮，指定用户可传 `permission={"type": 0, "specify_user_ids": [user_id]}`，频道指定身份组可传 `permission={"type": 3, "specify_role_ids": [role_id]}`。详见 [按钮协议](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/msg-btn.html)。

图文卡片使用 `article_card(title, description, url=..., pic_url=...)` 构造后传给 `card=`。

### 单聊流式回复

```python
from qqbot import C2CMessage


async def answer(message: C2CMessage) -> None:
    async with message.stream(content_type="text") as stream:
        await stream.write("第一段。")
        await stream.finish("第二段。", suggest_prompt=["展开说明", "举个例子"])
```

每次调用发送一帧，使用 `/stream_messages`。SDK 串行发送，维护递增的 `index`、上一帧返回的 ID 和回复序号。请先将模型产生的零散 token 合并成适当大小的分片，并按平台频率限制节流。`finish()` 的普通结束状态为 10，带建议时直接为 20。建议最多三条，每条最多 20 个字符。

已开始且正常退出的流会自动补一个结束帧。空流不会发包，异常退出不会把半截回复标为成功。需要全量替换模式或建议生成状态 11 时，直接使用 `bot.messages.send_stream`。也可用 `bot.messages.stream_c2c(user_openid, msg_id=...)` 手工创建流，`msg_seq` 为起始值或共享的序号分配函数。

## 富媒体与素材管理

```python
from pathlib import Path
from qqbot import FileType

file = await bot.files.upload_group(group_openid, FileType.FILE, path=Path("report.pdf"))
await bot.messages.send_group(group_openid, media=file, msg_id=incoming_id, msg_seq=1)

image = await bot.files.upload_c2c(
    user_openid, FileType.IMAGE, file_data=png_bytes, file_name="plot.png"
)
await bot.messages.send_c2c(user_openid, media=image, msg_id=other_id, msg_seq=1)
```

- `url`、`file_data`、`path`、`upload_id` 四选一。`file_data` 接收字节或纯 Base64，解码后不超过 5 MiB。内联和已完成的分片上传须传文件名。
- `path` 走完整分片协议，支持至 200 MiB，具体类型的额度和大小以平台为准。预处理在工作线程完成，按服务端的分片配置上传，最多并发 4 片。SDK 识别从 0 或 1 开始的索引，校验分片覆盖范围及文件是否被替换。对象存储 PUT 使用独立会话，不附带机器人凭证。
- 群聊、单聊的 `file_info` 仅在相应场景使用，并注意 `ttl`。`srv_send_msg=True` 会让平台直接发消息，成功后不要再次发送。
- 频道和频道私信用 `file_image=` 传路径或字节，SDK 构造 multipart。也可按权限使用 `embed`、`ark`、`image`。
- Markdown 素材库单独使用 `asset = await bot.images.upload("plot.png")`。可使用 `asset["url"]` 引用素材，使用 `bot.images.iter_all()` 查询。删除前确认正在使用的消息和模板。

## 群管理和频道

```python
async for member in bot.groups.iter_members(group_openid):
    if member.get("member_role") == "owner":
        break

async for guild in bot.guilds.iter_all():
    channels = await bot.channels.list(guild["id"])
```

列表方法提供单页结果，`iter_*` 异步迭代器按需取下一页。频道身份组的 `guilds.iter_role_members(guild_id, role_id)` 识别 `next` 游标，短页并不代表结束。群禁言可用 `groups.mute_settings(group_openid)` 查询，返回的 `global_rule` 包含模式、定时和周期性规则。入群申请事件是 `GroupJoinRequest`，检查 `risk_tips`、`verify_info` 和审核人权限后，明确调用 `approve()` 或 `decline(reason)`。默认拒绝不会加入黑名单。SDK 不会自动批准申请或执行策略。

部分群管理接口处于内邀阶段。频道私域权限、管理员授权和群内角色各自独立。批量操作须检查返回值中的部分失败项目。跨机器人保存用户、群、频道标识时请包含 AppID 和场景。

## WebSocket 运行方式

```python
from qqbot import Intents, WebSocketOptions

intents = Intents.GROUP_AND_C2C_EVENT | Intents.INTERACTION
options = WebSocketOptions(initial_backoff=1, max_backoff=60)
await bot.start(intents, options=options)
```

默认查询 `/gateway/bot` 并运行推荐分片。单进程统一控制会话配额和每五秒的 IDENTIFY 并发。指定 `shard=(index, count)` 只运行一个分片，多进程部署请在外部协调登录节奏。只用普通网关可设置 `use_gateway_bot=False`。

- 每个分片有独立的接收循环和有界串行事件队列。处理较慢时仍会发心跳。回调中不要阻塞事件循环。网关断开后优先从已处理序号恢复，失效会话重新登录，明确拒绝的权限和分片配置错误会抛出 `GatewayError`。
- `bot.websocket.ready` 仅在全部目标分片就绪时为真。`wait_ready()` 请结合超时和启动任务一起使用。`WebSocketOptions.on_reconnect` 是接收 `ReconnectInfo` 的同步状态回调。
- `bot.stop()` 发出停止信号，`await bot.close()` 等待网关清理并释放自有会话。框架可在现有事件循环里用 `asyncio.create_task(bot.start(...))` 启动，关闭时等待该任务以接收异常。
- WebSocket 处理器异常会记录错误，后续事件继续消费。重连不能保证业务恰好执行一次。处理不能丢失的任务时，先持久化，再交给后台执行。

## Webhook 运行方式

[官方配置说明](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/webhook.html) 要求提供 HTTPS 地址，当前列出的端口为 80、443、8080、8443。SDK 集成了回调地址验证、Ed25519 签名校验、心跳、投递确认和去重。

在 aiohttp 中使用 [可运行示例](../examples/webhook_server.py)。在 Starlette 或 FastAPI 中可将 `hook.asgi` 作为只处理 HTTP 的挂载应用，注意挂载路径末尾的斜杠。也可以这样接到自己的路由上。

```python
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from qqbot import Webhook

# app 和 bot 的生命周期由宿主管理。每个机器人只构造一次 hook。
app = FastAPI()
hook = Webhook(bot)


@app.post("/qq/callback")
async def callback(request: Request) -> JSONResponse:
    result = await hook.handle(await request.body(), request.headers)
    return JSONResponse(content=result.body, status_code=result.status)
```

默认检查 300 秒时间窗。保持机器时钟同步。不得在验签前对 JSON 重新序列化。传入 `X-Bot-Appid` 时会校验与当前客户端是否一致。未签名的地址验证仅接受格式受限的 `op=13` 挑战。处理器成功后回复 `{"op":12,"d":0}`，抛出异常或超过并发限制时回复 `{"op":12,"d":1}`，不缓存该失败。

默认请求体上限 2 MiB，同时最多处理 128 次投递，成功记录最多 4096 条，保留 300 秒。相同事件并发重投会共享处理结果。缓存仅在本进程有效，缺少有效标识的事件无法依赖本地去重。生产部署推荐将事件可靠写入队列后快速返回，将业务处理放在消费者里。示例使用内存队列，进程崩溃会丢失尚未处理的任务。

## 错误处理

```python
from qqbot import APIError, AuthenticationError, RateLimitError, TransportError

try:
    profile = await bot.users.me()
except AuthenticationError:
    raise
except RateLimitError as exc:
    print("限流", exc.code, exc.retry_after)
except APIError as exc:
    print("请求被拒绝", exc.status, exc.code, exc.trace_id)
except TransportError:
    raise
```

按 `code` 和 `status` 判断，不依赖错误文案。`QQError` 是 SDK 异常基类。`ProtocolError` 表示对端返回了不符合预期的数据。参数检查使用 `ValueError`。异步审核成功码 304023、304024 保留原响应，后续等待 `MESSAGE_AUDIT_PASS` 或 `MESSAGE_AUDIT_REJECT`。

`40011027` 会触发一次换票。对 GET 和明确含 `msg_id + msg_seq` 的请求，SDK 在 50000000–59999999 时按指数退避并加入随机抖动。分片 API 明确允许重试的 `40093001` 只在申请、分片确认和无直接发送的合并流程中有限重试。网络超时、主动发送结果未知、拒收或限流时，不会盲目重发消息。应用仍需按单接口 QPS 和业务额度限速。

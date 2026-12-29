# 事件和订阅位

`EventType` 使用网关原始事件名。`EventType.GROUP_MESSAGE_CREATE.intent` 返回 `Intents.GROUP_AND_C2C_EVENT`。用按位或合并需要的订阅位。WebSocket 在登录时提交这些位，Webhook 在开放平台管理端勾选事件。

```python
from qqbot import EventType, GroupMessage, Intents

intents = Intents.GROUP_AND_C2C_EVENT | Intents.INTERACTION


@bot.on(EventType.GROUP_AT_MESSAGE_CREATE)
async def handle(message: GroupMessage) -> None:
    if message.content.strip().endswith("/ping"):
        await message.reply("pong")
```

所有事件都提供 `name`、`event_id`、`sequence`、`raw`、`raw_data` 以及接收它的 `client`。`raw` 是完整信封，`raw_data` 是对象形式的 `d`。`RESUMED` 的 `d` 可能是字符串，请用 `raw["d"]`。SDK 对未识别的事件返回 `Event` 并正常分发。

## 订阅依据

- [通用载荷](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) 与 [事件详情](https://bot.q.qq.com/wiki/develop/api-v2/autogen/) 可以核对 49 个事件的订阅位。群成员加入、退出和入群申请使用第 24 位，群成员角色变更使用第 25 位。
- [开放论坛](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) 和 [音视频成员进出](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/audio_or_live_channel_member.html) 的 9 个事件有独立说明。上述总表未列位值，SDK 沿用 [qq-botpy 1.2.1](https://pypi.org/project/qq-botpy/1.2.1/) 的 `flags.py` 中第 18、19 位。上线前请验证机器人实际授权。
- `READY`、`RESUMED` 是两个网关会话事件，无需额外订阅。合计 60 个名称。已合并的 `GROUP_MSG_RECEIVE`、`GROUP_MSG_REJECT` 由 `GROUP_BOT_RECV_SCOPE_CHANGE` 取代。
- 订阅第 25 位后，能否接收群全量消息仍受群内接收设置影响。`Message` 处理器覆盖两种群消息、单聊、频道消息和频道私信，不会收到撤回通知。

## 网关会话

`Intents.NONE`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`READY`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/websocket.html) | `Ready` |
| [`RESUMED`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/websocket.html) | `Event` |

## 频道与子频道变更

`Intents.GUILDS` · `1 << 0`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`GUILD_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/guild_create.html) | `GuildEvent` |
| [`GUILD_UPDATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/guild_update.html) | `GuildEvent` |
| [`GUILD_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/guild_delete.html) | `GuildEvent` |
| [`CHANNEL_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/channel_create.html) | `ChannelEvent` |
| [`CHANNEL_UPDATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/channel_update.html) | `ChannelEvent` |
| [`CHANNEL_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/channel_delete.html) | `ChannelEvent` |

## 频道成员

`Intents.GUILD_MEMBERS` · `1 << 1`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`GUILD_MEMBER_ADD`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/guild_member.html) | `GuildMemberEvent` |
| [`GUILD_MEMBER_UPDATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/guild_member.html) | `GuildMemberEvent` |
| [`GUILD_MEMBER_REMOVE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/guild_member.html) | `GuildMemberEvent` |

## 私域频道消息

`Intents.GUILD_MESSAGES` · `1 << 9`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`MESSAGE_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/event.html) | `ChannelMessage` |
| [`MESSAGE_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) | `DeletedMessage` |

## 频道表情表态

`Intents.GUILD_MESSAGE_REACTIONS` · `1 << 10`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`MESSAGE_REACTION_ADD`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/emoji.html) | `ReactionEvent` |
| [`MESSAGE_REACTION_REMOVE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/emoji.html) | `ReactionEvent` |

## 频道私信

`Intents.DIRECT_MESSAGE` · `1 << 12`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`DIRECT_MESSAGE_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/event.html) | `DirectMessage` |
| [`DIRECT_MESSAGE_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) | `DeletedMessage` |

## 开放论坛

`Intents.OPEN_FORUM_EVENT` · `1 << 18`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`OPEN_FORUM_THREAD_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) | `ForumEvent` |
| [`OPEN_FORUM_THREAD_UPDATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) | `ForumEvent` |
| [`OPEN_FORUM_THREAD_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) | `ForumEvent` |
| [`OPEN_FORUM_POST_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) | `ForumEvent` |
| [`OPEN_FORUM_POST_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) | `ForumEvent` |
| [`OPEN_FORUM_REPLY_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) | `ForumEvent` |
| [`OPEN_FORUM_REPLY_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/open_forum.html) | `ForumEvent` |

## 音视频与直播子频道

`Intents.AUDIO_OR_LIVE_CHANNEL_MEMBER` · `1 << 19`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`AUDIO_OR_LIVE_CHANNEL_MEMBER_ENTER`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/audio_or_live_channel_member.html) | `AudioEvent` |
| [`AUDIO_OR_LIVE_CHANNEL_MEMBER_EXIT`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/audio_or_live_channel_member.html) | `AudioEvent` |

## 群成员与入群申请

`Intents.GROUP_MEMBER_EVENT` · `1 << 24`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`GROUP_JOIN_REQUEST`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_join_request.html) | `GroupJoinRequest` |
| [`GROUP_MEMBER_ADD`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_member_add.html) | `GroupEvent` |
| [`GROUP_MEMBER_REMOVE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_member_remove.html) | `GroupEvent` |

## QQ 群与单聊

`Intents.GROUP_AND_C2C_EVENT` · `1 << 25`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`GROUP_MEMBER_ROLE_CHANGE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_member_role_change.html) | `GroupEvent` |
| [`GROUP_BOT_PERMISSION_CHANGE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_bot_permission_change.html) | `GroupEvent` |
| [`GROUP_BOT_PROACTIVE_MSG_CHANGE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_bot_proactive_msg_change.html) | `GroupEvent` |
| [`GROUP_BOT_RECV_SCOPE_CHANGE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_bot_recv_scope_change.html) | `GroupEvent` |
| [`GROUP_ADD_ROBOT`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_add_robot.html) | `GroupEvent` |
| [`GROUP_DEL_ROBOT`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_del_robot.html) | `GroupEvent` |
| [`GROUP_AT_MESSAGE_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_at_message_create.html) | `GroupMessage` |
| [`GROUP_MESSAGE_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/group_message_create.html) | `GroupMessage` |
| [`C2C_MESSAGE_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/c2c_message_create.html) | `C2CMessage` |
| [`C2C_MSG_RECEIVE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/c2c_msg_receive.html) | `FriendEvent` |
| [`C2C_MSG_REJECT`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/c2c_msg_reject.html) | `FriendEvent` |
| [`FRIEND_ADD`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/friend_add.html) | `FriendEvent` |
| [`FRIEND_DEL`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/friend_del.html) | `FriendEvent` |
| [`SUBSCRIBE_MESSAGE_STATUS`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/subscribe_message_status.html) | `SubscriptionStatus` |

## 按钮、菜单与其他互动

`Intents.INTERACTION` · `1 << 26`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`INTERACTION_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/autogen/event/interaction_create.html) | `Interaction` |

## 频道消息审核

`Intents.MESSAGE_AUDIT` · `1 << 27`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`MESSAGE_AUDIT_PASS`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/event.html) | `MessageAudit` |
| [`MESSAGE_AUDIT_REJECT`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/event.html) | `MessageAudit` |

## 私域论坛

`Intents.FORUMS_EVENT` · `1 << 28`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`FORUM_THREAD_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |
| [`FORUM_THREAD_UPDATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |
| [`FORUM_THREAD_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |
| [`FORUM_POST_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |
| [`FORUM_POST_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |
| [`FORUM_REPLY_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |
| [`FORUM_REPLY_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |
| [`FORUM_PUBLISH_AUDIT_RESULT`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/forum.html) | `ForumEvent` |

## 音频状态

`Intents.AUDIO_ACTION` · `1 << 29`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`AUDIO_START`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) | `AudioEvent` |
| [`AUDIO_FINISH`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) | `AudioEvent` |
| [`AUDIO_ON_MIC`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) | `AudioEvent` |
| [`AUDIO_OFF_MIC`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) | `AudioEvent` |

## 公域频道消息

`Intents.PUBLIC_GUILD_MESSAGES` · `1 << 30`

| 事件与官方文档 | SDK 对象 |
| --- | --- |
| [`AT_MESSAGE_CREATE`](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/event.html) | `ChannelMessage` |
| [`PUBLIC_MESSAGE_DELETE`](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/payload.html) | `DeletedMessage` |

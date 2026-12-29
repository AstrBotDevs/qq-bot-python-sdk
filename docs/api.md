# 接口对照表

核对日期为 2026-12-29。以 [QQ Bot API v2 文档](https://bot.q.qq.com/wiki/develop/api-v2/) 的服务端 HTTP 路由及事件为范围，[变更记录](https://bot.q.qq.com/wiki/develop/api-v2/changelog.html) 更新至 2026-12-25。表中方法均从 `Client` 实例调用，点击功能名可查参数、权限和限频。大部分 ID 按字符串传入。入群审批策略中的 `group_ids` 是数字群号列表。

下表对应 **92 个不同的 HTTP 方法与路径组合**，包括 [自动生成的索引](https://bot.q.qq.com/wiki/develop/api-v2/autogen/) 中的 49 个接口、频道手写页、表情表态、分片网关和素材管理。SDK 拆为 93 个方法，整频道与批量成员禁言共用同一路径。鉴权、扫码和兼容接口另列，不计入此数。路由及请求示例由本地测试核对，实际调用仍受机器人资质、授权、灰度、配额限制。

- 机器人及频道管理中部分能力只对私域机器人开放。音频接口另需音频权限。
- 表中的 `group_id` 和 `user_id` 在分片接口中仍指对应目标的 OpenID。频道的 `guild_id` 与 QQ 群的 `group_openid` 分属两套体系。
- 官方新增字段而 SDK 尚未命名时，可通过 `await bot.request(method, path, params=..., json=...)` 使用相同鉴权和错误处理。只接受相对 API 路径。

## 机器人与用户

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [获取用户基本信息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_info.get.html) | `users.get` | `GET /v2/users/{user_openid}/info` |
| [获取机器人详情](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/users_me.get.html) | `users.me` | `GET /users/@me` |
| [生成分享链接](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_generate_url_link.post.html) | `users.share_link` | `POST /v2/generate_url_link` |

## 网关

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [获取带分片 WSS 接入点](https://bot.q.qq.com/wiki/develop/api-v2/openapi/wss/shard_url_get.html) | `gateway.bot` | `GET /gateway/bot` |
| [获取通用 WSS 接入点](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/gateway.get.html) | `gateway.get` | `GET /gateway` |

## 消息与会话

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [创建频道私信会话](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/dms.html) | `messages.create_dm` | `POST /users/@me/dms` |
| [撤回单聊消息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_messages_message_id.delete.html) | `messages.recall_c2c` | `DELETE /v2/users/{user_openid}/messages/{message_id}` |
| [撤回子频道消息](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/recall.html) | `messages.recall_channel` | `DELETE /channels/{channel_id}/messages/{message_id}` |
| [撤回频道私信](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/dms.html) | `messages.recall_dm` | `DELETE /dms/{guild_id}/messages/{message_id}` |
| [撤回群聊消息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_messages_message_id.delete.html) | `messages.recall_group` | `DELETE /v2/groups/{group_openid}/messages/{message_id}` |
| [发送单聊消息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_messages.post.html) | `messages.send_c2c` | `POST /v2/users/{user_openid}/messages` |
| [发送子频道消息](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/send.html) | `messages.send_channel` | `POST /channels/{channel_id}/messages` |
| [发送频道私信](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/message/dms.html) | `messages.send_dm` | `POST /dms/{guild_id}/messages` |
| [发送群聊消息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_messages.post.html) | `messages.send_group` | `POST /v2/groups/{group_openid}/messages` |
| [流式发送单聊消息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_stream_messages.post.html) | `messages.send_stream` | `POST /v2/users/{user_openid}/stream_messages` |

## 富媒体

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [单聊分片上传完成](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_id_upload_part_finish.post.html) | `files.finish_c2c_part` | `POST /v2/users/{user_id}/upload_part_finish` |
| [群聊分片上传完成](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_id_upload_part_finish.post.html) | `files.finish_group_part` | `POST /v2/groups/{group_id}/upload_part_finish` |
| [单聊富媒体预上传](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_id_upload_prepare.post.html) | `files.prepare_c2c` | `POST /v2/users/{user_id}/upload_prepare` |
| [群聊富媒体预上传](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_id_upload_prepare.post.html) | `files.prepare_group` | `POST /v2/groups/{group_id}/upload_prepare` |
| [单聊富媒体上传](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_users_user_openid_files.post.html) | `files.upload_c2c` | `POST /v2/users/{user_openid}/files` |
| [群聊富媒体上传](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_files.post.html) | `files.upload_group` | `POST /v2/groups/{group_openid}/files` |

## Markdown 素材

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [完成素材图片上传](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/material-management.html) | `images.complete` | `POST /v2/media-images/complete` |
| [删除素材图片](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/material-management.html) | `images.delete` | `DELETE /v2/media-images/{image_id}/delete` |
| [查询有效素材图片](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/material-management.html) | `images.list` | `GET /v2/media-images` |
| [申请上传素材图片](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/material-management.html) | `images.prepare` | `POST /v2/media-images/prepare` |

## 互动

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [互动事件响应](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/interactions_interaction_id.put.html) | `interactions.ack` | `PUT /interactions/{interaction_id}` |

## 自定义菜单

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [查询全局自定义菜单](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_menu.get.html) | `menu.get` | `GET /v2/menu` |
| [修改全局自定义菜单](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_menu.put.html) | `menu.update` | `PUT /v2/menu` |

## 指令面板

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [创建指令面板](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_panels.post.html) | `panels.create` | `POST /v2/panels` |
| [删除指令面板](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_panels_panel_id.delete.html) | `panels.delete` | `DELETE /v2/panels/{panel_id}` |
| [查询指令面板详情](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_panels_panel_id.get.html) | `panels.get` | `GET /v2/panels/{panel_id}` |
| [查询指令面板列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_panels.get.html) | `panels.list` | `GET /v2/panels` |
| [修改指令面板](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_panels_panel_id.put.html) | `panels.update` | `PUT /v2/panels/{panel_id}` |
| [修改指令面板关联对象](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_panels_panel_id_target.put.html) | `panels.update_targets` | `PUT /v2/panels/{panel_id}/target` |

## QQ 群

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [查询群公告列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_announces.get.html) | `groups.announcements` | `GET /v2/groups/{group_openid}/announces` |
| [群黑名单查询（内邀）](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_member_blacklist.get.html) | `groups.blacklist` | `GET /v2/groups/{group_openid}/member_blacklist` |
| [获取机器人群内状态](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_bot_state.get.html) | `groups.bot_state` | `GET /v2/groups/{group_openid}/bot_state` |
| [获取群基本信息](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_info.get.html) | `groups.get` | `GET /v2/groups/{group_openid}/info` |
| [入群申请列表拉取](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_join_request_list.get.html) | `groups.join_requests` | `GET /v2/groups/{group_openid}/join_request_list` |
| [获取群成员信息（内邀）](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_members_member_openid.get.html) | `groups.member` | `GET /v2/groups/{group_openid}/members/{member_openid}` |
| [获取群成员列表（内邀）](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_members.get.html) | `groups.members` | `GET /v2/groups/{group_openid}/members` |
| [查询群禁言状态](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_restrict_chat_setting.get.html) | `groups.mute_settings` | `GET /v2/groups/{group_openid}/restrict_chat_setting` |
| [群成员批量移除](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_batch_remove_members.post.html) | `groups.remove_members` | `POST /v2/groups/{group_openid}/batch_remove_members` |
| [入群申请审批](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_approval_join_request_member_openid.post.html) | `groups.review_join_request` | `POST /v2/groups/{group_openid}/approval_join_request/{member_openid}` |
| [群黑名单操作（内邀）](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_member_blacklist.post.html) | `groups.update_blacklist` | `POST /v2/groups/{group_openid}/member_blacklist` |
| [设置群成员禁言](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_group_openid_restrict_chat_setting.post.html) | `groups.update_mutes` | `POST /v2/groups/{group_openid}/restrict_chat_setting` |

## 入群审批策略

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [创建入群自动审批策略](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy.post.html) | `strategies.create` | `POST /v2/groups/join_approval_strategy` |
| [删除入群自动审批策略](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy_strategy_id.delete.html) | `strategies.delete` | `DELETE /v2/groups/join_approval_strategy/{strategy_id}` |
| [执行入群自动审批策略](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy_strategy_id_execute.post.html) | `strategies.execute` | `POST /v2/groups/join_approval_strategy/{strategy_id}/execute` |
| [查询入群自动审批策略列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy.get.html) | `strategies.list` | `GET /v2/groups/join_approval_strategy` |
| [修改入群自动审批策略](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy_strategy_id.patch.html) | `strategies.update` | `PATCH /v2/groups/join_approval_strategy/{strategy_id}` |
| [修改入群自动审批策略的白名单号码](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/v2_groups_join_approval_strategy_strategy_id_whitelist_users.post.html) | `strategies.update_whitelist` | `POST /v2/groups/join_approval_strategy/{strategy_id}/whitelist_users` |

## 频道

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [创建频道身份组成员](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/put_guild_member_role.html) | `guilds.add_member_role` | `PUT /guilds/{guild_id}/members/{user_id}/roles/{role_id}` |
| [获取机器人在频道可用权限列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/api_permissions/get_guild_api_permission.html) | `guilds.api_permissions` | `GET /guilds/{guild_id}/api_permission` |
| [创建频道身份组](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/post_guild_role.html) | `guilds.create_role` | `POST /guilds/{guild_id}/roles` |
| [删除频道身份组](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/delete_guild_role.html) | `guilds.delete_role` | `DELETE /guilds/{guild_id}/roles/{role_id}` |
| [获取频道详情](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/guilds_guild_id.get.html) | `guilds.get` | `GET /guilds/{guild_id}` |
| [获取机器人频道列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/users_me_guilds.get.html) | `guilds.list` | `GET /users/@me/guilds` |
| [获取频道成员详情](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/get_member.html) | `guilds.member` | `GET /guilds/{guild_id}/members/{user_id}` |
| [获取频道成员列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/get_members.html) | `guilds.members` | `GET /guilds/{guild_id}/members` |
| [获取频道消息频率的设置详情](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/setting/message_setting.html) | `guilds.message_settings` | `GET /guilds/{guild_id}/message/setting` |
| [频道全员禁言](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/patch_guild_mute.html) | `guilds.mute` | `PATCH /guilds/{guild_id}/mute` |
| [频道指定成员禁言](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/patch_guild_member_mute.html) | `guilds.mute_member` | `PATCH /guilds/{guild_id}/members/{user_id}/mute` |
| [频道批量成员禁言](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/speak/patch_guild_mute_multi_member.html) | `guilds.mute_members` | `PATCH /guilds/{guild_id}/mute` |
| [删除频道成员](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/delete_member.html) | `guilds.remove_member` | `DELETE /guilds/{guild_id}/members/{user_id}` |
| [删除频道身份组成员](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/delete_guild_member_role.html) | `guilds.remove_member_role` | `DELETE /guilds/{guild_id}/members/{user_id}/roles/{role_id}` |
| [发送机器人在频道接口权限的授权链接](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/api_permissions/post_api_permission_demand.html) | `guilds.request_permission` | `POST /guilds/{guild_id}/api_permission/demand` |
| [获取频道身份组成员列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/member/get_role_members.html) | `guilds.role_members` | `GET /guilds/{guild_id}/roles/{role_id}/members` |
| [获取频道身份组列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/get_guild_roles.html) | `guilds.roles` | `GET /guilds/{guild_id}/roles` |
| [修改频道身份组](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/patch_guild_role.html) | `guilds.update_role` | `PATCH /guilds/{guild_id}/roles/{role_id}` |

## 子频道

| 功能 | 调用入口 | HTTP |
| --- | --- | --- |
| [音频控制](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/audio/audio_control.html) | `channels.audio` | `POST /channels/{channel_id}/audio` |
| [创建子频道](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/guilds_guild_id_channels.post.html) | `channels.create` | `POST /guilds/{guild_id}/channels` |
| [发表帖子](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/put_thread.html) | `channels.create_thread` | `PUT /channels/{channel_id}/threads` |
| [删除子频道](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/channels_channel_id.delete.html) | `channels.delete` | `DELETE /channels/{channel_id}` |
| [删除帖子](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/delete_thread.html) | `channels.delete_thread` | `DELETE /channels/{channel_id}/threads/{thread_id}` |
| [获取子频道详情](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/channels_channel_id.get.html) | `channels.get` | `GET /channels/{channel_id}` |
| [机器人上麦](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/audio/put_mic.html) | `channels.join_mic` | `PUT /channels/{channel_id}/mic` |
| [机器人下麦](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/audio/delete_mic.html) | `channels.leave_mic` | `DELETE /channels/{channel_id}/mic` |
| [获取子频道列表](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/guilds_guild_id_channels.get.html) | `channels.list` | `GET /guilds/{guild_id}/channels` |
| [获取子频道用户权限](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/channel_permissions/get_channel_permissions.html) | `channels.member_permissions` | `GET /channels/{channel_id}/members/{user_id}/permissions` |
| [获取子频道在线成员数](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role/get_online_nums.html) | `channels.online_count` | `GET /channels/{channel_id}/online_nums` |
| [添加精华消息](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/pins/put_pins_message.html) | `channels.pin` | `PUT /channels/{channel_id}/pins/{message_id}` |
| [获取精华消息](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/pins/get_pins_message.html) | `channels.pins` | `GET /channels/{channel_id}/pins` |
| [获取子频道身份组权限](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/channel_permissions/get_channel_roles_permissions.html) | `channels.role_permissions` | `GET /channels/{channel_id}/roles/{role_id}/permissions` |
| [获取帖子详情](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/get_thread.html) | `channels.thread` | `GET /channels/{channel_id}/threads/{thread_id}` |
| [获取帖子列表](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/forum/get_threads_list.html) | `channels.threads` | `GET /channels/{channel_id}/threads` |
| [删除精华消息](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/content/pins/delete_pins_message.html) | `channels.unpin` | `DELETE /channels/{channel_id}/pins/{message_id}` |
| [修改子频道](https://bot.q.qq.com/wiki/develop/api-v2/autogen/api/channels_channel_id.patch.html) | `channels.update` | `PATCH /channels/{channel_id}` |
| [修改子频道用户权限](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/channel_permissions/put_channel_permissions.html) | `channels.update_member_permissions` | `PUT /channels/{channel_id}/members/{user_id}/permissions` |
| [修改子频道身份组权限](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/channel/role-group/channel_permissions/put_channel_roles_permissions.html) | `channels.update_role_permissions` | `PUT /channels/{channel_id}/roles/{role_id}/permissions` |
| [添加表情表态](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/emoji.html) | `channels.add_reaction` | `PUT /channels/{channel_id}/messages/{message_id}/reactions/{type}/{id}` |
| [删除表情表态](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/emoji.html) | `channels.remove_reaction` | `DELETE /channels/{channel_id}/messages/{message_id}/reactions/{type}/{id}` |
| [分页拉取表态用户](https://bot.q.qq.com/wiki/develop/api-v2/server-inter/message/trans/emoji.html) | `channels.reaction_users` | `GET /channels/{channel_id}/messages/{message_id}/reactions/{type}/{id}` |

## 鉴权与扫码

- `await bot.get_access_token()` 调用 [POST /app/getAppAccessToken](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/access-token.html)，一般无需手动获取。
- `BotRegistration.create()` 调用 `POST https://q.qq.com/lite/create_bind_task`。
- `BotRegistration.poll(task)` 调用 `POST https://q.qq.com/lite/poll_bind_result`。扫码协议见 [接入指南](astrbot.md)。
- 预签名 URL 上的二进制 PUT 由 `files.upload_c2c(path=...)`、`files.upload_group(path=...)`、`images.upload(...)` 自动完成。它是对象存储操作，使用独立的 HTTP 会话。

## 兼容能力与排除项

以下旧版频道消息查询接口未在本次核对的官方文档中找到独立接口页。为迁移保留该方法，未计入上面的现行文档数量。调用前请在实际机器人上确认可用性。

| 调用入口 | HTTP |
| --- | --- |
| `messages.get_channel` | `GET /channels/{channel_id}/messages/{message_id}` |

不包括已下线的频道日程、频道公告、已弃用的子频道公告和旧 Token 鉴权。群公告查询仍在维护。群消息开关的两个旧事件已合并到 `GROUP_BOT_RECV_SCOPE_CHANGE`。小程序端 JS 接口、开放平台管理后台和第三方私有接口不属于服务端 Bot OpenAPI。

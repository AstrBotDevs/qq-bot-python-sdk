# 验证和维护

验证日期为 2026-12-29。以下记录区分公开文档、回环协议测试和真实 QQ 服务。真实账号只用于获授权的只读检查。仓库不包含测试账号的凭证、返回信息或扫码链接。

## 接口范围

- [QQ Bot API v2](https://bot.q.qq.com/wiki/develop/api-v2/) 文档构建版本 v1.56.1，[变更记录](https://bot.q.qq.com/wiki/develop/api-v2/changelog.html) 更新到 2026-12-25。
- 在线读取 198 页，按 HTTP 方法和路径去重得到 92 个业务路由。支持 93 个命名方法，整频道禁言与批量禁言共用一个路由。另有 AccessToken、扫码创建任务、轮询结果以及一个旧版频道查询。
- 自动索引的 49 个 HTTP 接口可比对 169 个顶层路径、查询和请求体参数，以及 147 个顶层响应字段名、158 个去重的嵌套字段名。嵌套字段按官方表名和字段名去重，排除已废弃字段。独立页面覆盖的接口按方法和路径检查。程序检查不能证明每个可选字段组合、权限、限频与实际平台行为完全一致。
- 49 个事件名及订阅位可从通用载荷和事件表交叉核对，另有 9 个独立页面中的事件名和 2 个网关会话事件。参见 [事件订阅依据](events.md)。
- [逐项对照表](api.md) 标明了已下线、废弃及保留兼容的范围。受邀、私域和管理员接口均需要对应资质。

## 构建与测试

本地验证使用 Linux 和 uv 0.13.9。覆盖率合并语句与分支，测试启用全部可选依赖。不同版本的解释器统计类型声明的方式有所差别。

| CPython | SDK 测试 | 覆盖率 |
| --- | --- | --- |
| 3.11.18 | 283 通过 | 93.00% |
| 3.12.14 | 283 通过 | 93.12% |
| 3.13.5 | 283 通过 | 93.12% |
| 3.14.10 | 283 通过 | 92.44% |
| 3.15.2 | 283 通过 | 92.44% |

- 在 Python 3.12 下使用最低运行依赖 aiohttp 3.11.18、cryptography 44.0.3、yarl 1.17.0 做兼容性测试。未安装 qrcode 时 282 通过、1 项终端二维码测试跳过。加入 qrcode 8.2 后 283 通过。
- 开启 asyncio 调试也通过全套测试。覆盖关闭期间换票、回调中关停、分片协同退出、慢任务取消和恢复、回调并发重投、分片上传失败清理。
- Python 3.11 全新虚拟环境只安装 wheel 和运行依赖后，60 个公开导出及 `py.typed` 可用，未安装 AstrBot、botpy 或 qrcode。加入锁定的测试依赖后 283 项通过。
- 将 sdist 解包到新目录后，`uv sync --locked --all-extras`、Ruff、mypy 和全部测试通过。再次构建的 wheel 与原件逐字节一致。两种分发包均通过 Twine 元数据检查。
- Ruff、严格 mypy、Pyright、ty 和 `uv check` 通过。Pyright 和 ty 未识别 aiohttp 用 attrs 生成的 `ClientWSTimeout(ws_close=...)` 参数，该行限定了这两项诊断的豁免。实测新旧 aiohttp 均可建立和关闭连接。
- `uv audit --locked` 检查 29 个锁定依赖，检查时未报告已知漏洞。最小依赖验证仅检查兼容性，部署时优先使用当前修复版本。
- 仓库提供 GitHub Actions 配置，含 Linux、macOS 和 Windows 测试任务。本次只在本地 Linux 运行，未向 GitHub 推送或触发远程 CI。

## 实际执行范围

| 项目 | 验证结果 |
| --- | --- |
| 生产鉴权 | `POST /app/getAppAccessToken` 成功 |
| 七个生产只读调用 | `users.me`、`gateway.get`、`gateway.bot`、`guilds.list`、`menu.get`、`panels.list("c2c")` 和 `images.list` 成功。空面板页可能只有 `is_end`，已补回归测试 |
| 真实 WebSocket | 完成 HELLO、IDENTIFY、READY、心跳与 ACK，然后正常关闭。未发送聊天消息 |
| 真实扫码服务 | 创建一次临时绑定任务并轮询至 `PENDING`，未由用户确认，未创建真实机器人。完成、过期、错误密钥和认证标签损坏在本地测试 |
| Webhook | 使用公开样例、独立签名和本地 HTTP、ASGI 测试。未修改 QQ 后台回调配置，未接收公网生产回调 |
| 业务写入 | 发送、撤回、分片上传、禁言、踢人、审批、菜单和权限变更均只在本地测试。未在真实账户批量探测权限 |
| AstrBot | 在 [3f2a32b](https://github.com/AstrBotDevs/AstrBot/commit/3f2a32be62f463215d4febad175fdb7e4e5e893b) 的独立工作树应用补丁，`uv sync --locked` 后未安装 `botpy`。全仓 Ruff 检查和 QQ 相关的 167 项测试通过，未跑 AstrBot 全仓测试。原始基线 158 项通过，两边均有既有的 aiosqlite 线程在事件循环退出后回调等警告 |

[签名安全页](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/interface-framework/sign.html) 展示的消息请求体字节与所列签名，在 Python cryptography 与 Node.js crypto 中均不能配对。SDK 始终严格验证时间戳拼接原始请求体的字节。已通过 [QQ 地址验证样例](https://bot.q.qq.com/wiki/develop/api-v2/dev-prepare/event-emit/webhook.html)、[腾讯 botgo 公开测试向量](https://github.com/tencent-connect/botgo/blob/fe31c0dfe469001e0f783d2f07e7de7bd08b403f/interaction/signature/interaction_test.go) 和独立生成的签名测试。请勿为了通过展示样例而重排 JSON 或绕过验签。

## 复现检查

```bash
uv sync --locked --all-extras
uv run --no-sync ruff format --check .
uv run --no-sync ruff check .
uv run --no-sync mypy
uv run --no-sync pytest --cov=qqbot --cov-report=term --cov-fail-under=90
uv build
uvx twine check --strict dist/*
```

以下是额外的开发检查。工具和漏洞数据库可能需要联网。

```bash
uv check --locked --all-extras
uvx pyright --pythonpath .venv/bin/python
uv audit --locked
```

默认测试不访问 QQ。回环服务接收实际请求并检查 URL、方法、查询、JSON、multipart、分片内容和 WebSocket 帧。`tests/test_contracts.py` 将公开 REST 方法、测试用例和接口对照表关联，防止增加方法时遗漏示例或文档。

以下命令访问公开文档，不需要密钥。QQ 更新导航、路由、请求字段、事件或变更记录时，先检查在线差异，按需修改 SDK、对照表和回归测试，再更新 `tools/check_reference.py` 中的日期。页面结构变化或网络错误也会令检查失败，应查看具体错误。

```bash
uv run --locked tools/check_reference.py
```

以下命令需要自己的测试机器人。第一条只换票并检查资料和普通网关。第二条还会读取其他资源并建立真实会话，收到 READY 即退出，会消耗会话配额。请避免与正在处理业务的实例争用分片。仅在信任本机代理设置时加入 `--trust-env`。需要为 WSS 单独配置代理的环境请检查 `WSS_PROXY`。

```bash
uv run --locked --env-file .env tools/live_check.py
uv run --locked --env-file .env tools/live_check.py --extended --websocket
```

发布前使用专用测试群和有权限的测试账号核验目标功能，特别是被动回复、流式收尾、媒体大小、回调送达和平台灰度。不要对生产群跑写入测试。

## 发布到 PyPI

更新 `pyproject.toml` 中的版本，执行 `uv lock` 并提交变更。主分支检查通过后，推送与版本对应的新标签（例如 `v0.1.0`）。`publish.yml` 会重新运行 SDK 检查，校验标签与已安装的 wheel 版本一致，再通过 `pypi` 环境的 Trusted Publishing 上传同一次构建的 wheel 和源码包。

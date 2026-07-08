---
title: Vikingbot 只读知识库问答与身份策略
summary: 补记本地 Vikingbot 改动：OpenAPI 只读资源问答、禁用工具硬拦截、固定身份回答、单 URI openviking_read 工具。
created: 2026-07-07
author: jiaxi.dai
tags: [log, vikingbot, readonly, identity, tools]
---

# 2026-07-07 - Vikingbot 只读知识库问答与身份策略

- 类型：功能/安全边界
- 背景：本地源码已在 Agent Memory 建立前改动，需要补记到 repo-local memory，避免后续 Agent 误删或绕过。
- 改动文件：
  - `bot/vikingbot/agent/context.py`
  - `bot/vikingbot/agent/loop.py`
  - `bot/vikingbot/agent/tools/factory.py`
  - `bot/vikingbot/agent/tools/ov_file.py`
  - `bot/vikingbot/channels/base.py`
  - `bot/vikingbot/channels/openapi.py`
  - `bot/vikingbot/config/schema.py`
  - `bot/workspace/TOOLS.md`
- 关键行为：
  - 系统身份从 VikingBot/OpenViking 助手调整为 Adams 开发的知识库助手；身份/开发者问题固定中文回答，不使用历史、记忆或检索扩写。
  - `ContextBuilder._is_identity_question` 命中时跳过 history、关闭 experience recall，并禁用 OpenViking tools 注入。
  - OpenAPI channel 增加 `RESOURCE_QA_DISABLED_TOOLS`，包括本地文件、命令执行、spawn、cron、图片生成、web search/fetch、资源写入和 memory commit。
  - `BaseChannelConfig.disabled_tools` 支持 channel 级禁用工具；`BaseChannel` 会合并 request metadata 与 channel config，并设置 `access_mode=qa_readonly`。
  - `AgentLoop` 在工具执行前检查 `disabled_tools`，并对只读 channel 中明显的本地文件、shell、代码修改请求直接拒答。
  - `AgentLoop` 在只读模式下清空 history、profile user list、memory peer ids 和 memory owner user ids，关闭普通 OpenViking tool 注入，并追加系统消息要求只使用 `viking://resources/`。
  - `OVFileTool` 增加只读资源判断；search/read/multi_read 在 `qa_readonly` 下只能访问 `viking://resources/`，且 search 结果会过滤 memory/skill。
  - 新增 `openviking_read(uri, level)` 单 URI 读取工具，批量读取仍使用 `openviking_multi_read`。
- 文档同步：`bot/workspace/TOOLS.md` 增加 `openviking_multi_read` 说明，并记录 e2e_perceptor road hazard 资源根 URI，不要猜短路径。
- 验证：
  - `python3 -m py_compile` 覆盖上述 Python 改动文件。
  - `python3 -m ruff check` 初次发现 `loop.py` 和 `openapi.py` import 排序问题；已运行 `python3 -m ruff check --fix bot/vikingbot/agent/loop.py bot/vikingbot/channels/openapi.py` 修复。
- 风险：
  - 只读安全边界需要行为级测试补强；当前只做静态/编译验证和 diff 级对齐。
  - 修改 OpenAPI channel 或 tool registry 时，要同时维护禁用工具列表、metadata 合并和执行层拦截。

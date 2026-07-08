---
title: Decisions
summary: 长期有效的技术决策、背景、替代方案和影响。
created: 2026-07-07
author: jiaxi.dai
tags: [decisions, adr]
---

# Decisions

只记录会影响后续实现、调试、测试、发布或架构演进的长期取舍。一次性过程写入 `log/`，不要伪装成决策。

## 记录格式

```markdown
## YYYY-MM-DD - 决策标题

- 背景：为什么需要这个决定。
- 决定：选择了什么。
- 替代方案：考虑过什么，为什么没有选。
- 影响：带来的约束、收益、风险和后续维护点。
- 状态：accepted | superseded | deprecated
```

## 当前决策

## 2026-07-07 - 外部 OpenAPI 访问默认只读知识库问答

- 背景：OpenAPI chat 入口可能暴露给外部用户，不能允许其查看部署机器文件、执行命令、修改代码、写资源或提交记忆。
- 决定：OpenAPI channel 对 resource QA 场景合并 `RESOURCE_QA_DISABLED_TOOLS`，返回 metadata `access_mode=qa_readonly`；`BaseChannel` 支持 channel config 的 `disabled_tools` 并合并到消息 metadata；`AgentLoop` 在工具执行前拦截禁用工具，并对明显的本地文件/命令/修改请求直接拒答。只读模式还会清空 profile/memory peer/owner user、清空历史，并关闭普通 OpenViking tool 注入，另加系统消息要求只使用 `viking://resources/`。
- 替代方案：只靠系统 prompt 约束模型。未采用，因为工具调用需要执行层硬拦截，不能只依赖模型自控。
- 影响：调整 OpenAPI 或 channel 工具权限时，要同时核对 `bot/vikingbot/channels/openapi.py`、`bot/vikingbot/channels/base.py`、`bot/vikingbot/agent/loop.py`、`bot/vikingbot/agent/tools/ov_file.py` 和 `bot/vikingbot/config/schema.py`。
- 状态：accepted

## 2026-07-07 - 身份问题不使用历史、记忆或检索扩写

- 背景：用户问 “你是谁/谁开发你” 这类问题时，历史消息或检索记忆可能导致身份漂移，或暴露实现细节。
- 决定：`ContextBuilder` 检测直接身份/开发者问题；命中时不注入历史，不启用 experience recall，并关闭 OpenViking tools。系统提示要求中文固定回答：“我是由 Adams 开发的知识库助手。”
- 替代方案：仅在 prompt 中提示身份。未采用，因为历史和召回内容仍可能污染身份回答。
- 影响：后续改身份策略时要同步更新 `_is_identity_question`、系统提示文字和相关测试/手工验证；不要把内部平台、运行时、工具名加入身份回答。
- 状态：accepted

## 2026-07-07 - qwen3-coder 按 OpenAI-compatible reasoning model 处理

- 背景：部分 OpenAI-compatible reasoning 模型拒绝 `max_tokens` 或非默认 temperature，需要 `max_completion_tokens` 和 reasoning effort 参数。
- 决定：不把 `qwen3-coder` 加入 `_REASONING_MODEL_PREFIXES`；`VLMConfig` 仍可为 GPT-5/o-series 透传 `reasoning_effort`，默认 `low`。
- 替代方案：只为具体部署写特殊分支。未采用，因为 prefix 规则与既有 GPT-5/o-series reasoning family 判断一致。
- 影响：使用 qwen3-coder/DashScope 时优先验证是否走 `max_tokens` 和 `extra_body.enable_thinking`；配置文档和 `ov.conf` 可以声明 `reasoning_effort`，但它只应影响 OpenAI reasoning families，不要记录真实 endpoint 或 key。
- 状态：accepted

## 2026-07-07 - embedding 入队全文内容保持完整

- 背景：`EmbeddingMsgConverter` 会把 `full_text` 或 vectorization text 放入 `content` 字段供 BM25 全文检索；超大内容可能放大队列消息、索引写入和下游处理风险。
- 决定：入队层保持 `context_data["content"]` 完整，遵守既有测试契约；如需保护向量库字段大小，在下游 adapter/collection 层截断。
- 替代方案：在 `EmbeddingMsgConverter` 截断。未采用，因为会破坏 full-content contract 和现有回归测试。
- 影响：BM25 content 仍是完整全文；队列 payload 风险需要另用下游写入限长或独立 capped 字段处理。
- 状态：accepted

## 2026-07-07 - 使用中文 repo-local Agent Memory

- 背景：用户要求给 OpenViking 建立 agent memory；当前对话和仓库 README_CN/docs/zh 均可支持中文记忆。
- 决定：根入口使用 `AGENT_MEMORY.md`，细分文档放在 `docs/agent-memory/`，`AGENTS.md` 只保留指针和维护规则；记忆正文使用简体中文。
- 替代方案：使用外部记忆服务，或只在 `AGENTS.md` 写长文档。前者不符合本技能的 repo-local 范围，后者会让入口过重且难以按需读取。
- 影响：后续 Agent 做非平凡改动前应先读 `AGENT_MEMORY.md`，有行为、配置、流程或文档结构变化时新增 dated log，并把稳定经验提升到核心文档。
- 状态：accepted

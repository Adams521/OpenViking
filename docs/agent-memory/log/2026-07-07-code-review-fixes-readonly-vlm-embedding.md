---
title: code review 修复只读访问、VLM reasoning 和 embedding content 契约
summary: 修复 code-review 发现的 readonly slash command 绕过、disabled_tools 与 qa_readonly 耦合、qwen3-coder 参数误判和 embedding content 截断回归。
created: 2026-07-07
author: jiaxi.dai
tags: [log, review, vikingbot, readonly, vlm, embedding]
---

# 2026-07-07 - code review 修复只读访问、VLM reasoning 和 embedding content 契约

- 类型：review follow-up / 安全边界 / 回归修复
- 背景：`$code-review` 指出本地 diff 中存在 read-only OpenAPI 访问边界绕过、channel config 语义耦合、qwen3-coder OpenAI-compatible 参数误判，以及 embedding 入队 content 截断破坏既有测试契约。
- 改动要点：
  - 新增 `vikingbot.channels.access_policy`，集中维护 `qa_readonly` 和只读禁用工具列表。
  - `BaseChannel.disabled_tools` 只负责隐藏工具；只有显式 `access_mode="qa_readonly"` 才进入资源库只读访问，并自动合并完整禁用工具策略。
  - `AgentLoop` 在 slash command 分支前拒绝 readonly 下的 `/new`、`/compact`、`/remember`。
  - `qa_readonly` 现在使用显式工具 allowlist，并在 schema 暴露和执行兜底两层限制为资源库读取/检索工具；普通消息不会触发 OpenViking session pre/post commit 或 session-context history 读取。
  - `openviking_read` / `openviking_multi_read` 在 `qa_readonly` 下只允许严格的 `viking://resources` 或 `viking://resources/...` URI，避免 `viking://` 根路径进入后端读取。
  - 只读资源 URI 校验会拒绝 `.`、`..`、编码后的路径穿越片段和 query/fragment；`openviking_search` 会按结果 URI 再过滤，避免未标 type 或误分类的 memory/skill 结果泄露到 resources。
  - `openviking_list` / `openviking_grep` / `openviking_glob` 在 `qa_readonly` 下也会按返回项 URI 再过滤，避免后端返回非 resource URI 时泄露 memory/skill URI 或 grep 命中内容。
  - identity/self-introduction 问题不再加载历史、profile、memory 或 experience；只读文本拦截收窄，允许资源库/知识库中的 shell、源码等主题问答。
  - readonly 文本拦截不再仅凭“部署 + 目录/代码/文件”拒绝知识库问答，只拦明确命令执行、修改、本地路径或部署电脑本地文件访问。
  - `qwen3-coder-*` 不再作为 OpenAI reasoning family，避免发送顶层 `reasoning_effort` 和 `max_completion_tokens`。
  - `EmbeddingMsgConverter` 恢复完整保存 `context_data["content"]`。
- 验证入口：
  - `uv run pytest tests/storage/test_embedding_msg_converter_tenant.py::test_embedding_msg_converter_preserves_full_content_without_vikingdb_truncation -q`
  - `uv run pytest tests/unit/test_vlm_reasoning_models.py bot/tests/test_channel_access_policy.py bot/tests/test_agent_loop_outcome.py -q`

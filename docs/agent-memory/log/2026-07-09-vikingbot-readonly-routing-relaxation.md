---
title: Vikingbot readonly routing relaxation
summary: 放宽 qa_readonly 对中文/中英混合代码问题的路由，并保留短本地历史支持“用中文回答”等追问。
created: 2026-07-09
author: Codex
tags: [vikingbot, readonly-qa, routing, code-intelligence]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: bot/vikingbot/agent
memory_status: draft
---

# Vikingbot readonly routing relaxation

## 背景

`qa_readonly` 飞书/外部问答通道之前的路由偏保守：中文或中英混合的“逻辑大概是怎样的”“处理流程和实现”容易落到纯 `openviking_search/read`，不会优先尝试 `openviking_code_*`。同时只读通道构造 prompt 时丢弃了本地会话历史，导致“用中文回答我”这类追问没有前文。

## 变更

- `QueryRouter` 增加中文代码意图词：定义、谁调用、调用链、影响范围、符号、类、函数、方法。
- `QueryRouter` 增加中文 hybrid 意图词：逻辑、流程、链路、怎么实现、如何实现、代码/实现关联问题。
- hybrid guidance 明确先用 `openviking_code_status/openviking_code_symbols` 定位代码证据，再结合 `openviking_search/read`。
- `AgentLoop` 的 `qa_readonly` 仍不加载 OpenViking session context、profile、memory 或 experience，但会带最近 4 条本地 user/assistant 文本历史，支持追问和语言偏好。

## 边界

工具 allowlist 没有放宽到本地文件、shell、写入、memory 或 profile；只读通道仍只能使用 `RESOURCE_QA_ALLOWED_TOOLS`，且安全拒绝逻辑保持不变。

## 验证

新增/更新测试覆盖：

- 中文 code 路由：`RoadHazard在哪里定义？`、`谁调用 RoadHazardPostProcessor？`、`影响范围`。
- 中文 hybrid 路由：`road hazard animal逻辑大概是怎样的`、`处理流程和实现`。
- `qa_readonly` 追问保留短本地历史，同时跳过 OpenViking commit/session context 和 memory/profile。

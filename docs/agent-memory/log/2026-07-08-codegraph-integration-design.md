---
title: Codegraph 集成设计草案
summary: 记录 OpenViking 使用 OV 管理的 resource-scoped Codegraph 索引增强代码智能的设计方向、边界和实施阶段。
created: 2026-07-08
author: codex
tags: [log, design, codegraph, code-intelligence, resources]
---

# 2026-07-08 - Codegraph 集成设计草案

- 类型：设计 / 方案收敛 / 长期维护
- 背景：围绕 `xs-perception` 这类主 C++ 大仓库，用户希望 OpenViking 同时利用知识库检索和 Codegraph 代码结构索引，提升模块总结、调用链、定义定位、影响面分析和调试排障能力。
- 设计产物：
  - 新增 [Codegraph 集成设计与实施计划](../../design/2026-07-08-codegraph-integration-design.md)。
- 关键决策：
  - 将能力定义为 OpenViking 的 `Code Intelligence` 层，Codegraph 是首个 provider，避免 Bot 或业务逻辑直接绑定 Codegraph schema。
  - `add_resource` 导入本地代码目录时，在 OV 数据目录中建立 resource-scoped Codegraph 索引，不混用用户仓库已有 `.codegraph`。
  - Codegraph 索引失败不使 resource 导入失败，但需要用户可见 warning、服务端 warning 日志和可观测状态。
  - 查询阶段不做临时索引；只使用 ready 索引，否则降级到 OV search/read。
  - Bot、CLI、HTTP 和 MCP 共享稳定代码智能 API；高级本地用户可通过 `ov codegraph workspace/exec` 使用 Codegraph 原生命令。
- 后续：
  - 先做 spike 验证 OV 数据目录 workspace 中建索引、路径映射、查询延迟和 fallback。
  - 再按 Phase 1-5 逐步实现索引生命周期、稳定 API、CLI/MCP、Bot 路由和长期 provider 兼容。

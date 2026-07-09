---
title: Add Resource Code Index Lifecycle Hook
summary: 记录 Story 2.4 将 add_resource 接入可选 Codegraph 索引构建生命周期，并保持普通资源导入非阻塞可用。
created: 2026-07-08
author: Codex
tags: [code-intelligence, add-resource, codegraph, lifecycle]
canonical_ref: local-worktree
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: openviking/codeint, openviking/service/resource_service.py
memory_status: draft
---

# Add Resource Code Index Lifecycle Hook

Story 2.4 新增 `openviking/codeint/lifecycle.py`，由 `CodeIndexBuildLifecycle` 组合
`CodeIndexService`、`ResourceSnapshotBuilder` 和 `CodegraphProvider`。它只使用 provider
的规范化 `ProviderBuildResult`，不把 Codegraph 命令执行放进服务层。

关键行为：

- `ResourceService.add_resource` 在普通 `process_resource(...)` 成功后才触发 code index
  lifecycle；普通导入返回 `{"status": "error"}` 时不触发。
- 仅当 `code_intelligence.enabled=true` 且 `build_on_add_resource=true` 时触发。
- `code_intelligence.wait=true` 只等待 code index lifecycle 终态，不改变顶层
  `wait` 对 semantic/vector queue 的语义。
- `code_intelligence.wait=false` 通过 `ResourceService._background_tasks` 管理后台构建。
- Git 异步导入仍只把规范化 `code_intelligence` 放进后台 `add_resource` 参数；preflight、
  target reservation 和 task queued stage 不触发 code index build。
- 外部解析队列路径不提前构建，返回 `missing` 状态；snapshot/provider/promotion 失败会
  写入失败或不兼容终态并保持 OV search/read 可用。
- 返回给调用方的 `code_intelligence` 使用 `ExternalCodeIndexStatus` allowlist，不暴露
  `workspace_path`、`index_path`、checkout/temp/provider raw path 或 stack trace。

验证记录见 Story 2.4 Dev Agent Record。全量 pytest 在当前环境被既有 optional/plugin
依赖和集成测试失败阻断；Story 2.4 相关 codeint/service/API 测试和 ruff 已通过。

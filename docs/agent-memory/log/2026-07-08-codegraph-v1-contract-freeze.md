---
title: Codegraph V1 合同冻结
summary: 记录 Story 1.2 将 OpenViking Codegraph 集成从 blocked 推进到 ready-for-implementation 的冻结决策。
created: 2026-07-08
author: codex
tags: [log, design, codegraph, code-intelligence, bmad]
---

# 2026-07-08 - Codegraph V1 合同冻结

- 类型：BMAD / 设计合同 / 实施准备
- 背景：Story 1.1 spike 证明 Codegraph CLI、本地 C++ 索引、一次性 OV-managed source snapshot 和 happy-path 路径映射可行，但 Epic 2 仍被 workspace、schema、状态机、redaction、stale、native exec 等合同问题阻塞。
- 产物：
  - 新增 [Codegraph V1 Contract Freeze](../../design/2026-07-08-codegraph-v1-contract-freeze.md)。
  - 更新 `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md` 为 `ready-for-implementation`。
  - 新增 Story artifact `_bmad-output/implementation-artifacts/1-2-freeze-v1-integration-contracts.md`。
- 冻结决策：
  - 公开启用字段为 `code_intelligence.enabled`，Codegraph 仅作为 provider 值。
  - V1 使用 OV data-dir owned clean source snapshot，full-copy semantics，可内部优化为 reflink/copy-on-write。
  - V1 runtime provider backend 使用 Codegraph CLI JSON，SQLite runtime backend deferred。
  - `/api/v1/code-intelligence/*` 是 V1 API namespace，现有 `/api/v1/code/*` AST API 保持兼容。
  - `ov codegraph workspace/exec` 仅 trusted local CLI；Bot/HTTP/MCP 不暴露 raw native exec。
  - 非 `ready` index 查询全部 fallback；`stale` 不返回 stale evidence。
  - metadata 写入需要 per-resource build lock、staging build、atomic rename，避免 false-ready。
  - redaction matrix 必须覆盖 home、temp、OV data-dir、source checkout、workspace escape、URI segment attack、provider metadata 和 unmapped result。
  - 复审后收窄 V1 Code Intelligence operation matrix 为 `status`、`symbols`、`definition`、`callers`、`callees`、`impact`；Codegraph-backed `references` 和 `outline` deferred，现有 AST `/api/v1/code/outline|search|expand` 保持兼容。
  - V1 snapshot 必须由 `ResourceSnapshotBuilder` 从已导入 resource materialized tree 生成 source manifest，`source_fingerprint` 来自过滤后的 manifest hash。
  - external status 必须是 allowlist DTO，不能透传 provider raw `status -j` 中的 workspace/index path。
  - `ov codegraph exec` V1 仅 local-process/same-host readonly commands。
  - Canonical spec 和 companions 已从 open questions 对齐到 resolved V1 decisions，并通过 `.gitignore` targeted exception 允许 `_bmad-output/specs/spec-codegraph-integration/**` 被提交。
- 后续：
  - Epic 2 可以开始实现 code index models/config、OV-managed workspace 和 lifecycle。
  - 实现时仍需以当前代码和测试为事实源，记忆只用于快速定位合同背景。

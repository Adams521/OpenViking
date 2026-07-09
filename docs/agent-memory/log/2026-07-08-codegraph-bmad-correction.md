---
title: Codegraph BMAD 合同修正
summary: 记录 Codegraph Integration spec/planning docs 对齐 V1 freeze 合同，前移 Epic 2 provider probe/build adapter 并澄清 wait 语义。
created: 2026-07-08
author: codex
tags: [log, bmad, spec, codegraph, code-intelligence]
---

# 2026-07-08 - Codegraph BMAD 合同修正

- 类型：BMAD / spec correction / planning correction
- 背景：critic review 发现 BMAD spec companions 和 planning artifacts 仍保留旧 layout、旧 lifecycle transition、Epic 3 provider probe 排期，以及 `wait` 语义歧义。
- 事实源：`docs/design/2026-07-08-codegraph-v1-contract-freeze.md` 是 V1 冻结合同；本次只修正文档和规划产物，不修改产品代码。
- 修正：
  - `_bmad-output/specs/spec-codegraph-integration/architecture-decisions.md`、`code-index-lifecycle.md`、`SPEC.md` 对齐冻结 layout：`<ov-data-dir>/code_indexes/<account>/<resource>/active/workspace`、`active/.codegraph`、`builds/`、`metadata.json`、`build.lock`。
  - `code-index-lifecycle.md` 对齐冻结状态机、per-resource lock、staging build、atomic metadata write、false-ready 防护和 stale/query fallback 行为。
  - `operational-contract.md`、`SPEC.md`、`epics.md` 明确顶层 `add_resource` `wait` 仍等待正常 resource ingestion/semantic queue；nested `code_intelligence.wait` 只在 `enabled=true` 且 `build_on_add_resource=true` 时等待 code intelligence build；查询路径绝不 build。
  - `provider-adapter.md`、`implementation-plan.md`、`epics.md` 将最小 Codegraph provider probe/build adapter 前移到 Epic 2，供 lifecycle 判断 `incompatible`、build failure 和 false-ready。
  - `_bmad-output/planning-artifacts/epics.md` 新增 Story 2.2 `Add Provider Probe And Build Adapter`，原 Epic 2 后续故事顺延为 2.3-2.6；Story 2.1 语义保持不变。
  - `_bmad-output/implementation-artifacts/sprint-status.yaml` 同步新故事编号和 Story 3.1 的 query-adapter 语义。
- 后续：
  - 下一步应创建 Story 2.2：`Add Provider Probe And Build Adapter`。
  - 后续 story 生成时以当前 `epics.md` 和 sprint status 为准，避免使用旧 2.2 workspace story 作为下一张卡。

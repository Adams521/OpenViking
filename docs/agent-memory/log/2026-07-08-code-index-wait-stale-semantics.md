---
title: Code Index Wait And Stale Semantics
summary: 记录 Story 2.6 对 nested code_intelligence.wait、lock contention terminal wait、Git URL queued build status、source_fingerprint reuse/stale 标记和 query-readiness foundation 的实现边界。
created: 2026-07-08
author: GPT-5 Codex
tags: [code-intelligence, code-index, lifecycle, stale, wait-semantics]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: openviking/codeint, openviking/service/resource_service.py, tests/codeint, tests/service/test_resource_service_codeint.py
memory_status: draft
---

# Code Index Wait And Stale Semantics

Story 2.6 完成 Epic 2 lifecycle/status foundation，不进入 Epic 3 query API 或 Epic 4 CLI/MCP/Bot surfaces。

关键行为：

- 顶层 `add_resource(wait=true)` 仍只控制普通资源 ingestion 和 semantic/vector queue wait；只有 nested `code_intelligence.wait=true` 会等待 code index build terminal status。
- `ResourceService` 将 nested wait policy 显式传给 `CodeIndexBuildLifecycle.build_for_resource(..., wait_for_terminal=..., timeout=...)`；`code_intelligence.wait=false` 仍立即返回 `status=building` 并后台执行 lifecycle。
- lock contention 下，`wait_for_terminal=true` 不信任持锁期间读到的既有 terminal metadata；等待当前 writer 释放 `build.lock` 后再读取 `ready`/`failed`/`incompatible`，避免旧 `ready` 被误当成当前 build 结果。`wait_for_terminal=false` 保持非阻塞 `building`。
- Git URL 顶层 `add_resource(wait=false)` fast path 经 `enqueue_git_add_resource(...)` 返回 queued task 时，如果 nested code intelligence 启用且 build-on-add 打开，会附带 sanitized `code_intelligence.status=building`；真实 lifecycle 仍在后台 ingestion 完成后执行。
- `CodeIndexService.needs_rebuild(...)` 只复用带 matching `source_fingerprint` 的有效 `ready` metadata；缺失、malformed、非 ready、fingerprint mismatch 或显式 revision mismatch 都需要 rebuild。
- 已有 valid ready index 的 filtered source fingerprint 未变化时，lifecycle 跳过 provider build，不改写 ready metadata；变化时先写入 safe `stale` metadata，再进入 `building` 和 provider build。
- `CodeIndexService.mark_stale(...)` 会清除内部 `workspace_path`/`index_path`，清洗 provider metadata，并只保留安全 stale reason。
- `CodeIndexService.read_query_readiness(...)` 是只读 helper：读取现有 metadata 并为 missing/building/stale/failed/incompatible 返回 safe fallback reason，不 materialize snapshot、不调用 provider build/query、不触发 reindex。

验证：

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py
uv run ruff check openviking/codeint openviking/service/resource_service.py openviking/service/core.py openviking/utils/resource_processor.py openviking/server/routers/resources.py tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py
git diff --check
```

结果：初始实现 `117 passed`；review follow-up 修复后 `119 passed`，`ruff` 通过，`git diff --check` 通过。

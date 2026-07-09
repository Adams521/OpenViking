---
title: Code Index Provider Build Thread Offload
summary: 记录 Story 2.4 retry review follow-up：CodeIndexBuildLifecycle 将同步 provider build 放入线程，避免 wait=false 后台构建阻塞事件循环。
created: 2026-07-08
author: Codex
tags: [code-intelligence, codegraph, lifecycle, review-followup, asyncio]
canonical_ref: local-worktree
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: openviking/codeint/lifecycle.py, tests/service/test_resource_service_codeint.py
memory_status: draft
---

# Code Index Provider Build Thread Offload

Story 2.4 retry review follow-up 修复了 `code_intelligence.wait=false` 后台构建仍可能
阻塞事件循环的问题。

关键行为：

- `CodeIndexBuildLifecycle.build_for_resource(...)` 仍是 async lifecycle，但同步
  `provider.build(...)` 现在通过 `asyncio.to_thread(...)` 执行。
- 默认 `CodegraphProvider.build(...)` 内部使用 `subprocess.run(...)`；该阻塞调用不再运行在
  event loop 线程上。
- `ResourceService.add_resource(...)` 使用 `asyncio.create_task(...)` 调度 wait=false
  lifecycle 时，即使后续 await 让后台任务先启动，正常 add-resource 响应也不会等待
  provider build 完成。
- 新增服务回归使用 blocking fake provider 和一个主动 yield 的 watch-management seam，
  证明 `add_resource()` 在 provider release 前返回 `building`，随后测试释放后台任务。

验证记录见 Story 2.4 Dev Agent Record。该修复不改变 Story 2.5 warning UX、Story 2.6
wait/stale semantics、Epic 3 query/API 或 Epic 4 CLI/MCP/Bot surfaces。

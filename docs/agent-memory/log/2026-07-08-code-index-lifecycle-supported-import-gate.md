---
title: Code Index Lifecycle Supported Import Gate
summary: 记录 Story 2.4 review follow-up：add_resource 只对 repository/显式支持的导入触发 code index lifecycle，unsupported 导入返回 sanitized missing。
created: 2026-07-08
author: Codex
tags: [code-intelligence, add-resource, review-followup, lifecycle]
canonical_ref: local-worktree
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: openviking/service/resource_service.py, openviking/utils/resource_processor.py, tests/service/test_resource_service_codeint.py
memory_status: draft
---

# Code Index Lifecycle Supported Import Gate

Story 2.4 review follow-up 修复了 unsupported/non-code resources 仍可能触发
Codegraph lifecycle/provider build 的问题。

关键行为：

- `ResourceProcessor.process_resource(...)` 现在把 parser 的 `source_format` 透传到
  import result，供服务层做 code index eligibility 判断。
- `ResourceService.add_resource(...)` 只在 `source_format == "repository"` 或 import
  result 显式 `code_index_supported is True` 时启动 code index lifecycle。
- single-file、non-code directory、temp upload/archive、deferred external parse 等 unsupported
  路径保持资源导入成功，并返回 allowlist 后的 `code_intelligence.status="missing"`。
- Unsupported 路径不会调用 `build_for_resource()`，也不会创建后台 lifecycle task。
- 返回给调用方的 code-intelligence payload 仍只包含 sanitized external status 字段，不暴露
  raw local/temp/provider paths。

验证记录见 Story 2.4 Dev Agent Record。Review follow-up 的服务回归覆盖 single-file、
non-code directory、temp upload/archive 和 deferred external parse skips。

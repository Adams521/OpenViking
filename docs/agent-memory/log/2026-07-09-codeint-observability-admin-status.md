---
title: Code Intelligence observability and admin status
created: 2026-07-09
author: codex
tags: [code-intelligence, observability, telemetry, admin-api, testing]
---

# Code Intelligence observability and admin status

## 摘要

Story 5.1 为 Code Intelligence 增加安全的 operational visibility：build terminal failure、query fallback、provider query failure 会通过共享 helper 输出脱敏 warning log 和低基数字段 telemetry counters；管理员可通过资源级 admin status endpoint 读取既有安全 status DTO。

## 变更

- 新增 `openviking/codeint/observability.py`，集中构造安全事件 payload，并只按 `event`、`status`、`reason`、`operation`、`provider` 写 telemetry counter。
- `ResourceService._log_code_index_terminal_failure(...)` 改为委托共享 helper，保留 `event=code_index_build_failed` 等既有结构化 warning 字段。
- `CodeIntelligenceService` 在 non-ready fallback 和 `provider_query_failed` fallback 路径记录安全 fallback event；`provider_not_found` 仍保持 OK empty 且不计 fallback。
- `TelemetrySummaryBuilder` 增加 `code_intelligence` summary，避免把 resource URI、query、symbol、路径、snippet 或 error summary 放入 metric label。
- `GET /api/v1/admin/code-intelligence/status` 增加 read-only、resource-scoped、ROOT/ADMIN 授权保护的 status lookup，委托 `CodeIndexService.read_query_readiness(...)`，不扫描 workspace。

## 验证

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/service/test_resource_service_codeint.py tests/codeint/test_service.py tests/server/test_api_code_intelligence.py tests/server/test_admin_api.py::test_admin_code_intelligence_status_is_authorized_resource_scoped_and_safe tests/server/test_admin_api.py::test_admin_code_intelligence_status_requires_admin_auth tests/telemetry/test_execution.py
uv run ruff check openviking/codeint openviking/service/resource_service.py openviking/server/routers/code_intelligence.py openviking/server/routers/admin.py openviking/telemetry tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_code_intelligence.py tests/server/test_admin_api.py tests/telemetry/test_execution.py
git diff --check
```

结果：story-focused pytest `113 passed`；ruff 和 `git diff --check` 通过。完整 `tests/server/test_admin_api.py` 当前仍有既有 legacy cleanup source-name 断言失败，与 Code Intelligence status endpoint 无关。mypy 仍被既有 `span_models.py`、`tracer.py`、`resource_service.py` 类型问题阻塞。

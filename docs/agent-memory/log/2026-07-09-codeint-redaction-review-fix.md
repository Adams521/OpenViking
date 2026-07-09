---
title: Code Intelligence redaction review fix
created: 2026-07-09
author: codex
tags: [code-intelligence, redaction, review-fix, security]
---

# Code Intelligence redaction review fix

## 摘要

Story 5.1 code review 发现 provider metadata 和 observability scalar 的脱敏仍可能放行大小写变体和 credential-like 值。修复后，Code Intelligence 外部状态、admin status、build warning log 和 query fallback observability 共用 repeated URL decode + `casefold()` 的安全文本判断，并拒绝 `sk-*`、`api_key`/`api-key`、`token`、`secret`、`password`、`bearer` 等 credential-like marker。

## 变更

- `openviking/codeint/models.py` 增加统一安全文本 helper，先重复 URL decode，再 `casefold()` 后匹配 unsafe marker 和 credential-like pattern。
- `sanitize_code_index_status(...)` 现在对 ready/non-terminal 外部状态也过滤 provider version、schema version 和 capabilities，不再只覆盖 failed/incompatible/stale。
- `openviking/codeint/observability.py` 复用同一安全文本 helper，避免 build/query observability scalar 与 status DTO 使用不同脱敏规则。
- 覆盖 admin status、build warning log、query fallback 和 model sanitizer 的 uppercase、encoded、credential poison tests。

## 验证

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/service/test_resource_service_codeint.py tests/codeint/test_service.py tests/server/test_api_code_intelligence.py tests/server/test_admin_api.py
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_admin_api.py::test_admin_code_intelligence_status_is_authorized_resource_scoped_and_safe tests/server/test_admin_api.py::test_admin_code_intelligence_ready_status_redacts_provider_metadata_poison tests/server/test_admin_api.py::test_admin_code_intelligence_status_requires_admin_auth
uv run pytest -q -p no:cacheprovider -o addopts='' tests/telemetry/test_execution.py
uv run ruff check openviking/codeint openviking/service/resource_service.py openviking/server/routers/code_intelligence.py openviking/server/routers/admin.py openviking/telemetry tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_code_intelligence.py tests/server/test_admin_api.py tests/telemetry/test_execution.py
uv run mypy --follow-imports=skip openviking/codeint/observability.py openviking/codeint/service.py openviking/server/routers/admin.py openviking/telemetry/operation.py
```

结果：focused admin status、telemetry、ruff、focused mypy 通过。完整 requested pytest 仍只有既有 `test_legacy_cleanup_removes_only_legacy_namespaces` legacy cleanup source-name 断言失败，和 Story 5.1 redaction fix 无关。

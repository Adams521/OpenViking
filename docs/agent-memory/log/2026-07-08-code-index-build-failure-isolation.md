---
title: Code Index Build Failure Isolation
summary: 记录 Story 2.5 对 code index build 失败隔离、terminal metadata/provider metadata 清洗、用户 warnings 和 admin warning log 的实现边界。
created: 2026-07-08
updated: 2026-07-08
author: GPT-5 Codex
tags: [code-intelligence, code-index, resource-service, security, logging]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: .
memory_status: draft
---

# Code Index Build Failure Isolation

Story 2.5 将 Codegraph/code index 构建失败隔离在增强能力边界内：资源导入成功后，即使 provider 返回 `failed`/`incompatible` 或生命周期捕获异常，也不让 code index 失败反向污染普通 resource import 结果。

实现要点：

- `openviking.codeint.models` 提供中心化清洗 helper，用安全 error code/status 生成外部 warning 和 last_error summary，不复制 raw stderr、stack trace、provider-native JSON 或本地路径。
- terminal `failed`/`incompatible` 状态会对 provider metadata 做 allowlist/drop：只保留安全 token 形态的 `provider_version`、`schema_version` 和 `capabilities`，不可信 `last_error.code` 会降级为默认安全错误码。
- `CodeIndexService.write_metadata_atomic(...)` 会在写入 terminal `failed`/`incompatible` metadata 前清洗 `last_error`，并移除非 ready metadata 上的内部 `workspace_path`/`index_path`。
- `CodeIndexBuildLifecycle.build_for_resource(...)` 返回外部状态前统一清洗；lock contention 的 building warning 保持安全。
- `ResourceService._execute_code_index_lifecycle(...)` 对 wait=true 和 wait=false background 共享同一终端失败处理：返回/持久化安全 status，并发出一次结构化 admin warning log，字段包括 `event=code_index_build_failed`、resource/account/provider/status/error/duration/telemetry 信息。
- wait=false 的即时 `add_resource` 响应仍为 `code_intelligence.status=building`，后台失败只写 terminal metadata 和 admin warning log，不 fail resource task。

验证要点：

- 目标回归通过：`tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py`，结果 `107 passed`。
- 指定 ruff 范围通过：`openviking/codeint openviking/service/resource_service.py openviking/service/core.py openviking/utils/resource_processor.py openviking/server/routers/resources.py tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py`。
- `git diff --check` 通过。
- 全量 `tests` 当前不适合作为本故事门槛：collection 阶段缺少 `pytest-html` hook 支持、`psutil`、`google.genai`，且 CLI 组需要有效 OpenViking API key/服务状态。

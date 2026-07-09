---
title: Code Intelligence models and config
summary: 记录 Story 2.1 新增 Code Intelligence V1 模型、HTTP/config 校验和服务参数边界。
created: 2026-07-08
updated: 2026-07-08
author: Codex
tags: [code-intelligence, codegraph, bmad, config]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: .
memory_status: draft
---

# Code Intelligence models and config

Story 2.1 新增 `openviking.codeint` 模型边界，仅定义配置、metadata 和外部 status DTO，不执行 Codegraph CLI、不创建 workspace、不新增 code-intelligence API route。

关键合同：
- 公共 enablement 字段为 `code_intelligence`，provider 仅支持 `codegraph`。
- `CodeIntelligenceConfig` 使用 forbid-extra；未知嵌套字段和 unsupported provider 需要清晰失败。
- `ResourceService.add_resource(..., build_index=True)` 仍只表示既有 semantic/vector indexing；code intelligence 使用独立 `code_intelligence` 参数。
- `args` 不能注入 `code_intelligence` 等 add-resource 核心字段，避免进入 parser kwargs。
- 外部 status DTO 从内部 metadata 显式 allowlist 构造，不暴露 `workspace_path`、`index_path`、`source_fingerprint`、`resource_revision` 等内部字段。
- 外部 fallback 使用 forbid-extra `CodeIndexFallback`，仅允许 `mode`、`reason`、`operation`，避免通过 fallback 夹带内部路径。
- HTTP request validation 遵循现有 OpenViking 错误映射合同：schema validation 返回 HTTP 400 + `INVALID_ARGUMENT`，不为 `code_intelligence` 单独保留 422。
- `ResourceService` 不缓存或复活 TaskTracker singleton；任务跟踪仍由服务初始化安装的全局 tracker 管理。

验证入口：
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py`
- `uv run ruff check openviking/codeint openviking/server/routers/resources.py openviking/service/resource_service.py openviking_cli/utils/config/open_viking_config.py tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py`
- `uv run ruff check openviking/server/app.py`
- `git diff --check`

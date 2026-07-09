---
title: MCP readonly Code Intelligence tools
summary: 记录 Story 4.3 在 /mcp 新增 readonly Code Intelligence tools、strict resource URI 校验、service-backed fallback 和输出脱敏边界。
created: 2026-07-09
author: Codex
tags: [mcp, code-intelligence, readonly, safety]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: openviking/server/mcp_endpoint.py
memory_status: draft
---

# MCP readonly Code Intelligence tools

Story 4.3 在现有 `/mcp` FastMCP endpoint 新增 `code_status`、`code_symbols`、`code_definition`、`code_callers`、`code_callees`、`code_impact` 六个只读工具。

实现边界：

- MCP code intelligence tools 只接受 `validate_strict_resource_uri` 认可的 `viking://resources/...`，在调用 service 前拒绝本地路径、HTTP URL、裸 `viking://`、`viking://user/...`、query/fragment、encoded slash、空值和非字符串值。
- operation tools 构造 `CodeOperationRequest` 并调用 `get_service().code_intelligence` 的 stable service method；`code_status` 走 `index_service.resolve_workspace` + `read_query_readiness`，不触发 provider query。
- tools 使用 `run_in_threadpool` 包住同步 service/readiness 调用，避免阻塞 event loop。
- MCP formatter 只输出 compact text，不接入 structured content；文本只渲染 service-safe DTO 中的 operation/status、resource URI、index status、fallback/warnings、counts、safe node/edge rows 和 bounded snippets。
- 输出 formatter 会二次过滤显式敏感 marker，避免 fake/buggy DTO 中的 local absolute path、OV data-dir path、temp upload path、`.codegraph`、`metadata.json`、`build.lock`、workspace/index path、stdout/stderr 或 stack trace 泄露到 MCP tool text。
- 现有 AST MCP tools `code_outline`、`code_search`、`code_expand` 保持独立兼容；未新增 `references`、`outline`、workspace/exec/reindex/build/wait 等 MCP tools。

验证入口：

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code_intelligence.py
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code.py tests/server/test_mcp_endpoint.py
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py
uv run ruff check openviking/server/mcp_endpoint.py tests/server/test_mcp_endpoint_code_intelligence.py
git diff --check
```

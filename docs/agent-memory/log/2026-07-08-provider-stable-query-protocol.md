---
title: Codegraph provider stable query protocol
summary: 记录 Story 3.1 对 provider protocol、normalized query DTO、Codegraph JSON query/call graph/impact parsing和 provider-boundary sanitization 的实现边界。
created: 2026-07-08
updated: 2026-07-08
author: Codex
tags: [code-intelligence, codegraph, provider, stable-queries]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: openviking/codeint/providers
memory_status: draft
---

# Codegraph Provider Stable Query Protocol

Story 3.1 扩展了 `openviking/codeint/providers/base.py` 的内部 provider protocol：在保留 Epic 2 `probe(...)` / `build(...)` 生命周期合同的同时，新增 `symbols(...)`、`definition(...)`、`callers(...)`、`callees(...)`、`impact(...)` 以及 provider-neutral query request/result、node、location、edge DTO。

实现边界：

- `status` 仍由既有 `CodegraphProvider.probe(...)` 与 `CodeIndexService.read_query_readiness(...)` 表达；没有新增第二套 provider status 状态机。
- Codegraph-native command execution 和 JSON parsing 只在 `openviking/codeint/providers/codegraph.py` 内部处理。
- 查询方法只接受已 promoted 的 OV-managed `active/workspace`；`builds/<id>/workspace` staging 路径只保留给 build/probe-after-build，不可用于 stable query operations。
- 查询错误沿用 sanitized `CodeIndexLastError` 模式，新增的 `provider_query_failed` / `provider_query_input_missing` 只返回泛化 summary，不透传 raw stdout/stderr、绝对路径或 `.codegraph` 内部路径。
- Provider JSON 中非法 location 数值（例如 `lineStart: 0`、负数 column）必须在 `providers/codegraph.py` 内归一化为 `provider_json_shape_invalid`，不能让 Pydantic `ValidationError` 越过 provider 边界。
- Query command `returncode == 0` 时必须先解析 JSON，再在 JSON 解析失败的文本输出路径上归类 `not found` / `uninitialized`；合法 JSON snippet/source 里的这些词应保留为 evidence，不能误判为 provider error。
- Story 3.1 没有新增 HTTP API、CLI、MCP、Bot surface，也没有把 query methods 接入 lifecycle 或 service runtime query orchestration。

验证入口：

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py
uv run ruff check openviking/codeint tests/codeint
git diff --check
```

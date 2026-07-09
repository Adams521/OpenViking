---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 3.1: Expand Provider Protocol For Stable Queries

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 OpenViking maintainer，
我希望把 Epic 2 的 provider adapter 扩展为支持稳定查询操作的内部协议，
以便 Codegraph 兼容性、provider-native JSON 解析和错误归一化继续隔离在 provider 边界内，而后续 service/API/CLI/MCP/Bot 只消费 normalized code evidence。

## Acceptance Criteria

1. Given Epic 2 的 `CodeIntelligenceProvider` 目前只包含 `probe(...)` 和 `build(...)`，when Story 3.1 完成，then provider protocol 暴露 V1 稳定查询能力所需的内部方法/DTO：`symbols`、`definition`、`callers`、`callees`、`impact`，并且保留现有 `probe`/`build` 行为不破坏。
2. Given V1 `status` 能力已由 Epic 2 `probe`/metadata readiness 基础覆盖，when Story 3.1 处理 provider protocol，then 必须明确 status 与现有 probe/readiness 的关系；不得重复实现会与 `CodeIndexService.read_query_readiness(...)` 或 `CodegraphProvider.probe(...)` 冲突的第二套状态机。
3. Given Codegraph CLI JSON 是 V1 runtime backend，when provider 查询方法运行，then `CodegraphProvider` 使用 JSON-capable commands：`query -p <workspace> -j`、`callers -p <workspace> -j`、`callees -p <workspace> -j`、`impact -p <workspace> -j`，并根据 operation-specific limit/kind/depth 传参。
4. Given Codegraph `query` 同时支撑 `symbols` 和 `definition`，when adapter 解析结果，then `symbols` 返回匹配符号集合，`definition` 返回 exact/disambiguated symbol 的 definition evidence；二者都返回 normalized provider result model，而不是 provider-native JSON。
5. Given Codegraph status/query/callers/callees/impact JSON fixtures，when adapter tests run，then every in-scope V1 command parses successfully, unsupported/malformed/non-JSON/text error output returns sanitized provider query error, and provider-native raw output does not leak past `openviking/codeint/providers/codegraph.py`.
6. Given provider output includes file paths, line ranges, snippets, scores, graph nodes, edges, or affected symbols，when provider methods return，then result DTOs retain only typed normalized evidence fields needed by later service/path-mapping stories; user-facing `viking://resources/...` URI mapping, redaction budgets, HTTP response formatting, CLI/MCP/Bot surfaces are not implemented in this story.
7. Given provider errors or fixture payloads contain absolute local paths, OV data-dir paths, `.codegraph`, raw stderr, stack traces, or unexpected provider metadata，when provider query failure is normalized，then `last_error` / warnings / test-visible summaries use safe allowlisted codes and generic summaries only.
8. Given Story 3.1 is provider protocol only，when implementation is complete，then it does not create `/api/v1/code-intelligence/*` routes, `CodeIntelligenceService` runtime query orchestration, stable `ov code` commands, trusted `ov codegraph` commands, MCP tools, Vikingbot tools/router changes, or changes to existing AST `/api/v1/code/outline|search|expand`.
9. Given Epic 2 behavior is already done，when Story 3.1 tests run，then Story 2.1-2.6 regression coverage for config validation, probe/build adapter, workspace metadata, add-resource lifecycle, failure warning sanitization, wait/stale/query-readiness foundation remains green.

## Tasks / Subtasks

- [x] Extend internal provider protocol and normalized DTOs (AC: 1, 2, 4, 6)
  - [x] Update `openviking/codeint/providers/base.py` with query request/result DTOs using Pydantic V2 `extra="forbid"` where serialized or test-validated.
  - [x] Add provider method signatures for `symbols(...)`, `definition(...)`, `callers(...)`, `callees(...)`, and `impact(...)` to `CodeIntelligenceProvider`.
  - [x] Keep `probe(...)` and `build(...)` signatures and behavior backward compatible for Epic 2 lifecycle callers.
  - [x] Represent `status` explicitly in docs/tests as existing `probe(...)` plus `CodeIndexService.read_query_readiness(...)`; only add a provider `status(...)` method if it delegates to existing probe/status parsing without creating a second status model.
  - [x] Define request fields narrowly: workspace path/code-index root, operation input (`query` or `symbol`), optional `kind`, optional `limit`, optional `depth`, and `include_snippets`/snippet controls only if adapter can honor them internally without service/API scope creep.
  - [x] Define result fields narrowly: operation, provider, status/error, nodes/evidence, provider-safe metadata, filtered/error counts if available. Mark any workspace/provider path field as internal and never external-user-safe.
- [x] Implement Codegraph stable query methods inside the provider adapter (AC: 3, 4, 5, 7)
  - [x] Keep all command execution and JSON parsing in `openviking/codeint/providers/codegraph.py`.
  - [x] Reuse existing binary resolution, `_run(...)`, version/support helpers, `_parse_json_object(...)` style, `_validate_ov_workspace(...)`, and sanitized `_error(...)` patterns rather than duplicating provider plumbing.
  - [x] `symbols(...)`: call `codegraph query <search> -p <workspace> -j`, pass `-k <kind>` when provided, pass `-l <limit>` when provided, parse JSON array/object shapes into normalized symbol evidence.
  - [x] `definition(...)`: call `codegraph query <symbol> -p <workspace> -j`, parse the best exact/disambiguated definition candidate(s); do not implement cross-file service disambiguation beyond provider-normalized evidence.
  - [x] `callers(...)`: call `codegraph callers <symbol> -p <workspace> -j`, parse `callers` evidence into typed nodes/edges.
  - [x] `callees(...)`: call `codegraph callees <symbol> -p <workspace> -j`, parse `callees` evidence into typed nodes/edges.
  - [x] `impact(...)`: call `codegraph impact <symbol> -p <workspace> -j`, pass `-d <depth>` when provided, parse affected symbols/files plus node/edge counts.
  - [x] Normalize provider failure cases: non-zero exit, zero-exit non-JSON, top-level help/text output, missing required fields, unsupported shapes, uninitialized index, not-found symbol, and raw stderr/path-heavy failures.
  - [x] Do not parse Codegraph-backed `references` or `outline`; they remain deferred from V1.
- [x] Add fixture-driven provider tests for every stable operation (AC: 3, 4, 5, 7, 9)
  - [x] Extend `tests/codeint/test_provider_codegraph.py` or add a provider-query-specific test module under `tests/codeint/`.
  - [x] Add fixtures under `tests/codeint/providers/fixtures/` for valid `query -j`, exact definition query, `callers -j`, `callees -j`, and `impact -j` output.
  - [x] Add malformed/non-JSON/text-error fixtures for each command family where behavior differs.
  - [x] Assert exact command tuples, including `-p <workspace>` and `-j`; assert optional `-l`, `-k`, and `-d` placement.
  - [x] Assert parser outputs normalized DTOs and rejects unknown/unsafe provider-native fields when they would otherwise leak.
  - [x] Assert unsafe strings such as `/home/...`, `/tmp/...`, `active/workspace`, `builds/`, `.codegraph`, `metadata.json`, `build.lock`, `stderr`, and `Traceback` do not appear in safe error summaries.
  - [x] Keep existing provider probe/build tests green.
- [x] Preserve Epic 2 lifecycle/readiness behavior (AC: 1, 2, 8, 9)
  - [x] Do not modify `ResourceService.add_resource(...)` or lifecycle scheduling unless a tiny import/export update is unavoidable.
  - [x] Do not call provider query methods from `CodeIndexBuildLifecycle`; build lifecycle must remain build-only.
  - [x] Do not make `CodeIndexService.read_query_readiness(...)` call provider commands, snapshot materialization, or rebuild logic.
  - [x] Ensure query methods require an already validated OV-managed `active/workspace` or staging workspace path and never inspect the original checkout path.
- [x] Preserve story boundaries and records (AC: 8, 9)
  - [x] Do not add `openviking/server/routers/code_intelligence.py`.
  - [x] Do not add or modify Bot/MCP/Rust CLI/stable CLI command surfaces.
  - [x] Do not change existing `/api/v1/code/outline`, `/api/v1/code/search`, or `/api/v1/code/expand`.
  - [x] Do not implement service-level path mapping, URI redaction budgets, fallback response productization, or result serialization for product clients; Story 3.2/3.3/3.4 own those layers.
  - [x] Update this story's Dev Agent Record, File List, Change Log, and sprint tracking only after implementation.
- [x] Review Follow-ups (AI) - Verdict: Changes Requested
  - [x] [AI-Review][HIGH] Normalize malformed provider location line/column fields to sanitized `provider_json_shape_invalid` instead of allowing uncaught `ValidationError`.
  - [x] [AI-Review][MEDIUM] Reject query operations against `builds/<id>/workspace` staging paths; query operations must use promoted `active/workspace`.
  - [x] [AI-Review][LOW] Add query not-found normalization regression tests asserting `provider_not_found` without raw stderr/path leakage.
- [x] Review Follow-ups (AI) - Retry Verdict: Changes Requested
  - [x] [AI-Review][MEDIUM] Parse successful JSON query output before text-error classification so snippet/source text containing `not found` or `uninitialized` remains normalized evidence.
  - [x] [AI-Review][MEDIUM] Replace loose query test `dict[str, str]` kwargs with typed kwargs so mypy accepts `limit`/`depth`-capable helper calls.

## Dev Notes

### Scope Boundary

- Story 3.1 is the first Epic 3 story and must stay at the internal provider boundary.
- In scope:
  - provider protocol signatures and DTOs for `symbols`、`definition`、`callers`、`callees`、`impact`;
  - Codegraph CLI JSON command invocation/parsing for those operations;
  - provider-level normalized result/error models;
  - fixture-driven provider tests.
- Out of scope:
  - HTTP `/api/v1/code-intelligence/*`;
  - stable `CodeIntelligenceService` runtime query orchestration unless limited to type-only protocol helpers with no runtime service call path;
  - service-level path mapper/redaction/budget enforcement;
  - stable CLI, trusted native CLI, MCP, Vikingbot, Bot router;
  - Codegraph-backed `references` and `outline`;
  - query-time indexing or rebuild.
- Query paths must never build indexes. Provider query methods must assume caller has already selected a `ready` OV-managed workspace.

### Current Code State From Stories 2.1-2.6

- `openviking/codeint/models.py` currently defines:
  - `CodeIntelligenceConfig(enabled=False, provider="codegraph", build_on_add_resource=True, wait=True)` with `extra="forbid"`;
  - `CodeIndexStatus`: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `CodeIndexLastError`, `CodeIndexFallback`, `InternalCodeIndexMetadata`, and `ExternalCodeIndexStatus`;
  - `sanitize_code_index_metadata(...)` and `sanitize_code_index_status(...)` for terminal/stale response cleanup.
- `openviking/codeint/providers/base.py` currently has only the Epic 2 minimal protocol:
  - `ProviderProbe`;
  - `ProviderBuildRequest`;
  - `ProviderBuildResult`;
  - `CodeIntelligenceProvider.probe(...)`;
  - `CodeIntelligenceProvider.build(...)`.
- `openviking/codeint/providers/codegraph.py` currently owns:
  - `REQUIRED_CAPABILITIES = {"status", "symbols", "definition", "callers", "callees", "impact"}`;
  - command capability probing for `status`, `query`, `callers`, `callees`, and `impact`;
  - supported Codegraph version range `>=1.2.0,<2.0.0`;
  - supported schema/extraction version `"24"`;
  - OV-managed workspace validation for `active/workspace` and `builds/<build_id>/workspace`;
  - Codegraph `status -j` parsing and `build(...)` command invocation;
  - sanitized provider error codes such as `provider_json_parse_failed`, `provider_not_found`, `provider_workspace_outside_ov`, and `provider_build_failed`.
- `CodegraphProvider.probe(...)` and `build(...)` require provider index evidence under `workspace/.codegraph`. Older planning docs mention sibling `active/.codegraph`; current implementation and Story 2.2/2.3 review follow-ups converged to `active/workspace/.codegraph`. Preserve the current implementation unless a correct-course explicitly changes it.
- `openviking/codeint/index_service.py` currently:
  - resolves `<storage.workspace>/code_indexes/<account>/<resource>/`;
  - manages `active/workspace`, `builds/`, `metadata.json`, and `build.lock`;
  - writes metadata atomically;
  - validates `ready` metadata has `active/workspace`, `active/workspace/.codegraph`, and `source_fingerprint`;
  - provides `mark_stale(...)`, `needs_rebuild(...)`, and read-only `read_query_readiness(...)`.
- `openviking/codeint/lifecycle.py` currently:
  - materializes source snapshots from `VikingFS`;
  - runs provider build through `asyncio.to_thread(...)`;
  - promotes ready indexes;
  - reuses unchanged `ready` indexes by `source_fingerprint`;
  - marks changed ready indexes `stale` before rebuild;
  - waits for terminal metadata under lock contention when nested `code_intelligence.wait=true`.
- `openviking/service/resource_service.py` currently:
  - keeps `build_index` for semantic/vector indexing only;
  - runs code index lifecycle only after successful normal resource import and only for eligible repository/code-index-supported imports;
  - returns sanitized `missing`, `building`, `ready`, `failed`, or `incompatible` code intelligence status according to Epic 2 semantics;
  - logs terminal build failures with safe structured fields.

### Local Codegraph Evidence

- Local command evidence captured for this story on 2026-07-08:
  - `codegraph --version` -> `1.2.0`.
  - `codegraph status --help` supports `-j, --json`.
  - `codegraph query --help` supports `-p/--path`, `-l/--limit`, `-k/--kind`, and `-j/--json`.
  - `codegraph callers --help` and `codegraph callees --help` support `-p/--path`, `-l/--limit`, and `-j/--json`.
  - `codegraph impact --help` supports `-p/--path`, `-d/--depth`, and `-j/--json`.
- Local JSON shape evidence:
  - `codegraph query CodegraphProvider -p . -j` returned a JSON array of entries with `node` and `score`; each node included `kind`, `name`, `qualifiedName`, `filePath`, language, and line/column fields.
  - `codegraph callers CodegraphProvider -p . -j` returned an object with `symbol` and `callers`.
  - `codegraph callees build_for_resource -p . -j` returned an object with `symbol` and `callees`.
  - `codegraph impact CodegraphProvider -p . -j` returned an object with `symbol`, `depth`, `nodeCount`, `edgeCount`, and `affected`.
- These local shapes are implementation evidence, not an external product contract. The adapter must isolate them behind normalized DTOs and fixture tests.

### Provider DTO Guidance

- Keep DTOs provider-neutral where possible:
  - `ProviderQueryRequest` or operation-specific request models;
  - `ProviderCodeNode` / `ProviderCodeLocation` / `ProviderCodeEvidence`;
  - `ProviderQueryResult` with operation, status, nodes/evidence, filtered count, and `last_error`;
  - operation enum or literals for `symbols`, `definition`, `callers`, `callees`, `impact`.
- Avoid adding a dependency. Use stdlib, Pydantic V2, and existing model patterns.
- Distinguish internal provider paths from external user-safe paths:
  - provider result can carry a provider/workspace-relative path candidate for later mapping;
  - it must not claim a `viking://resources/...` URI in Story 3.1 unless the story also implements the service path mapper, which is out of scope here;
  - any DTO field that may contain workspace/provider path data should be clearly internal and excluded from external status DTOs.
- Do not store raw provider JSON in result DTOs. If metadata is needed for debugging, keep it allowlisted and typed.
- Treat provider output as untrusted:
  - validate top-level JSON shape per operation;
  - coerce only safe scalar fields;
  - tolerate absent optional fields by returning empty evidence or sanitized error, not by leaking raw payload;
  - never copy raw stderr/stdout into `CodeIndexLastError.summary`.

### Architecture And Contract Requirements

- V1 stable operations are `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`.
- Codegraph-backed `references` and `outline` are deferred. Existing AST `/api/v1/code/outline|search|expand` remains compatible and should not be touched.
- Provider-specific schema and CLI assumptions stay in `openviking/codeint/providers/codegraph.py` and tests.
- Bot, HTTP, CLI, MCP, and future `CodeIntelligenceService` must not parse provider-native JSON.
- Provider query methods must use `ready` OV-managed indexes only. Do not start snapshot materialization, `CodegraphProvider.build(...)`, `CodeIndexBuildLifecycle`, or resource reindex from query code.
- Path filtering and output budgets are later service/tool work, but Story 3.1 must make that work possible by returning typed path candidates, line ranges, snippets, node counts, and filtered/error counts rather than raw JSON.

### Existing File Surfaces To Update

- Likely update files:
  - `openviking/codeint/providers/base.py`;
  - `openviking/codeint/providers/codegraph.py`;
  - `openviking/codeint/providers/__init__.py` if new stable provider-boundary DTOs should be exported;
  - `openviking/codeint/models.py` only if DTOs are shared beyond provider package;
  - `openviking/codeint/__init__.py` only if shared DTOs are intentionally part of the internal code-intelligence package export;
  - `tests/codeint/test_provider_codegraph.py` or a new focused `tests/codeint/test_provider_codegraph_queries.py`;
  - `tests/codeint/providers/fixtures/*`.
- Files that should not be modified for Story 3.1:
  - `openviking/server/routers/code_intelligence.py`;
  - `openviking/service/resource_service.py`;
  - `openviking/codeint/lifecycle.py` unless only import/export typing forces a tiny change;
  - `openviking/codeint/index_service.py` unless only import/export typing forces a tiny change;
  - Bot/MCP code under `bot/` or server MCP endpoints;
  - Rust CLI command surfaces under `crates/`;
  - existing AST code API routers.

### Previous Story Intelligence

- Story 2.1 established provider-neutral config, strict Pydantic validation, status enums, and external DTO redaction. Reuse strict model style and do not add ad hoc dictionaries.
- Story 2.2 established Codegraph provider probe/build isolation, supported Codegraph `1.2.0`, extraction version `24`, command-specific JSON capability probing, and sanitized provider errors. Expand this adapter; do not bypass it.
- Story 2.3 established OV-managed workspace/materialization/metadata primitives, `active/workspace/.codegraph` index evidence, atomic metadata writes, and promotion rollback. Provider query methods should consume the active workspace selected by those primitives.
- Story 2.4 hooked add-resource to optional code index build after successful normal import and moved provider build off the event loop for wait=false background behavior. Do not alter add-resource semantics in this story.
- Story 2.5 centralized sanitized terminal status/warnings and safe structured admin warning logs. Query errors should reuse safe error patterns and must not reintroduce raw path/log leaks.
- Story 2.6 added final wait/stale semantics and `CodeIndexService.read_query_readiness(...)`. Story 3.1 should build on this as the future query-service readiness gate, not replace it.
- Current worktree already contains uncommitted Epic 2 implementation artifacts and product changes. Treat current files as source of truth and do not revert unrelated modifications.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- The actionable implementation guidance for Story 3.1 is the current uncommitted Epic 2 code-intelligence worktree and BMAD artifacts, not older committed history.
- Useful carryover from recent history: readonly/resource boundaries, path redaction, lock correctness, and event-loop non-blocking behavior require tests instead of assumptions.

### Latest Technical Information

- No new external package, SDK, or framework is required.
- No web documentation lookup is required for this story because it is a repo-local provider-protocol expansion using the installed local Codegraph CLI evidence listed above.
- Keep tests fake-runner/fixture based; normal CI must not require Codegraph to be installed.

### Testing Requirements

- Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py
uv run ruff check openviking/codeint tests/codeint
git diff --check
```

- If a new provider-query test module is added, include it explicitly in the pytest command.
- If any HTTP route or response shape is touched unexpectedly, also run:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_resources.py
uv run ruff check openviking/server/routers/resources.py tests/server/test_api_resources.py
```

- Full `tests` may still be blocked by unrelated optional environment issues observed in Story 2.5/2.6: missing pytest-html hook support for `tests/oc2ov_test`, missing `psutil`, missing `google.genai`, and CLI tests requiring a valid OpenViking API key/service state. Report that gap if it remains.

### Project Structure Notes

- Keep provider protocol and Codegraph parsing under `openviking/codeint/providers/`.
- Keep shared model exports intentional and small; do not make provider-native result shapes a public product contract.
- Keep tests under `tests/codeint/` and fixtures under `tests/codeint/providers/fixtures/`.
- Do not add product docs, CLI commands, MCP schemas, Bot tools, or HTTP routers in this story.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 3.1]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Provider Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/provider-adapter.md#Protocol]
- [Source: _bmad-output/specs/spec-codegraph-integration/implementation-plan.md#Phase 2: Stable Code Intelligence API]
- [Source: _bmad-output/specs/spec-codegraph-integration/architecture-decisions.md#Stable Operations]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#3-provider-backend-and-v1-operation-scope]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Redaction test matrix]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-2-add-provider-probe-and-build-adapter.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-3-create-ov-managed-code-workspace-and-metadata.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-4-hook-add-resource-to-optional-index-build.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-5-isolate-build-failures-and-warnings.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-6-implement-wait-and-stale-semantics.md#Dev Notes]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/providers/base.py]
- [Source: openviking/codeint/providers/codegraph.py]
- [Source: openviking/codeint/index_service.py#CodeIndexService.read_query_readiness]
- [Source: tests/codeint/test_provider_codegraph.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- Red: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph_queries.py` failed before implementation with missing `ProviderQueryOperation` export.
- Green focused: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py` -> 37 passed.
- Regression: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` -> 97 passed, 4 warnings.
- Lint: `uv run ruff check openviking/codeint tests/codeint` -> All checks passed.
- Memory: `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` -> ok for memory index/core/log checks.
- Whitespace: `git diff --check` -> passed.
- Review red: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph_queries.py` -> 2 failed, 22 passed; failures reproduced uncaught `ValidationError` for invalid location numbers and staging workspace query returning `ready`.
- Review green focused: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph_queries.py` -> 24 passed, 4 warnings.
- Review regression: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` -> 104 passed, 4 warnings.
- Review lint: `uv run ruff check openviking/codeint tests/codeint` -> All checks passed.
- Review memory: `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` -> ok for memory index/core/log checks.
- Review whitespace: `git diff --check` -> passed.
- Retry type red: `uv run mypy --follow-imports=skip openviking/codeint/providers/base.py openviking/codeint/providers/codegraph.py tests/codeint/test_provider_codegraph_queries.py` -> failed with 3 `arg-type` errors for `**dict[str, str]` query kwargs.
- Retry behavior red: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph_queries.py` -> 1 failed, 24 passed, 4 warnings; reproduced successful JSON snippet text misclassified as provider failure.
- Retry focused green: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph_queries.py` -> 25 passed, 4 warnings.
- Retry regression: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` -> 105 passed, 4 warnings.
- Retry lint: `uv run ruff check openviking/codeint tests/codeint` -> All checks passed.
- Retry mypy: `uv run mypy --follow-imports=skip openviking/codeint/providers/base.py openviking/codeint/providers/codegraph.py tests/codeint/test_provider_codegraph_queries.py` -> Success: no issues found in 3 source files.
- Retry memory: `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` -> ok for memory index/core/log checks.
- Retry whitespace: `git diff --check` -> passed.
- Clean review closeout: independent reviewer returned `Verdict: Approve` with no actionable findings; required pytest -> 105 passed, 4 warnings; ruff passed; mypy passed; `git diff --check` passed.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 3.1 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses current repository implementation and completed Story 2.1-2.6 artifacts as source-of-truth context.
- Added strict provider query DTOs and protocol methods for `symbols`, `definition`, `callers`, `callees`, and `impact` without adding a provider `status(...)` method; status remains existing `probe(...)` plus `CodeIndexService.read_query_readiness(...)`.
- Implemented Codegraph JSON command execution/parsing inside `openviking/codeint/providers/codegraph.py`, including workspace validation, workspace-relative internal paths, normalized nodes/edges/counts, and sanitized query failure results.
- Added fixture-driven query tests covering command tuples, valid query/definition/callers/callees/impact payloads, malformed/non-JSON/text failures, unsupported shapes, and unsafe path rejection while keeping Epic 2 probe/build/readiness regressions green.
- Preserved story boundaries: no HTTP route, CLI, MCP, Bot, lifecycle, service runtime query orchestration, AST route, path-mapping, URI-budget, or product-client serialization changes were made for Story 3.1.
- Resolved review finding [HIGH]: malformed provider location numbers now return sanitized `provider_json_shape_invalid` query results instead of uncaught Pydantic `ValidationError`.
- Resolved review finding [MEDIUM]: query methods reject staging workspace paths before invoking Codegraph; probe/build staging behavior remains unchanged.
- Resolved review finding [LOW]: query not-found normalization is covered for symbols, definition, callers, callees, and impact with raw stderr/path leakage assertions.
- Resolved retry review finding [MEDIUM]: `_query(...)` now parses zero-exit JSON before text-error classification, preserving snippet/source evidence containing `not found` or `uninitialized`.
- Resolved retry review finding [MEDIUM]: provider query tests now use typed query kwargs and pass the requested mypy diagnostic.
- Clean review approval closeout completed; Story 3.1 status moved to `done` with sprint tracking synced.

### File List

- `_bmad-output/implementation-artifacts/3-1-expand-provider-protocol-for-stable-queries.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-08-provider-stable-query-protocol.md`
- `openviking/codeint/models.py`
- `openviking/codeint/providers/__init__.py`
- `openviking/codeint/providers/base.py`
- `openviking/codeint/providers/codegraph.py`
- `tests/codeint/test_provider_codegraph_queries.py`
- `tests/codeint/providers/fixtures/callers.json`
- `tests/codeint/providers/fixtures/callees.json`
- `tests/codeint/providers/fixtures/impact.json`
- `tests/codeint/providers/fixtures/malformed_json.txt`
- `tests/codeint/providers/fixtures/not_found.txt`
- `tests/codeint/providers/fixtures/query_definition.json`
- `tests/codeint/providers/fixtures/query_outside_workspace.json`
- `tests/codeint/providers/fixtures/query_symbols.json`

### Change Log

- 2026-07-08: Created Story 3.1 with stable provider query protocol context, current Epic 2 implementation intelligence, and status `ready-for-dev`.
- 2026-07-08: Implemented Story 3.1 provider protocol expansion, Codegraph stable query adapter parsing, fixture coverage, memory log, and status `review`.
- 2026-07-08: Addressed code review findings - 3 items resolved; Story 3.1 remains `review`.
- 2026-07-08: Addressed retry code review findings - 2 items resolved; Story 3.1 remains `review`.
- 2026-07-08: Clean review approved with no actionable findings; Story 3.1 marked `done`.

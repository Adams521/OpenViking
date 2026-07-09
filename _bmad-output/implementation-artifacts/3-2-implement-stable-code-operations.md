---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 3.2: Implement Stable Code Operations

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 OpenViking Code Intelligence consumer，
我希望通过内部 `CodeIntelligenceService` 调用稳定的 `symbols`、`definition`、`callers`、`callees`、`impact` 操作，
以便上层 HTTP/CLI/MCP/Bot 后续只消费 provider-neutral DTO，而不解析 Codegraph-native output。

## Acceptance Criteria

1. Given Epic 2 index lifecycle and Story 3.1 provider query protocol already exist, when Story 3.2 implements stable code operations, then a new internal service layer calls `CodeIntelligenceProvider.symbols(...)`、`definition(...)`、`callers(...)`、`callees(...)`、`impact(...)` through `ProviderQueryRequest` and never calls Codegraph CLI or parses provider-native JSON directly.
2. Given a resource index metadata status is `ready`, when any stable operation is called, then the service resolves the OV-managed `active/workspace` through `CodeIndexService`, invokes the matching provider method exactly once, and returns a provider-neutral service result DTO with operation, provider, index status, result nodes, graph edges/counts, filtered count, checked timestamp, and sanitized error data when present.
3. Given provider output changes within the Story 3.1 adapter contract, when service callers use Story 3.2 DTOs, then service result shape remains stable and contains no raw provider JSON, raw stdout/stderr, provider command tuple, absolute workspace path, `.codegraph` path, or Codegraph-specific schema field names.
4. Given the index status is `missing`, `building`, `stale`, `failed`, or `incompatible`, when a stable operation is called, then the service does not invoke the provider, does not wait, does not build/rebuild, does not mutate lifecycle metadata, and returns a minimal provider-neutral not-ready result derived from `CodeIndexService.read_query_readiness(...)`; the full fallback contract, suggested tools, warning log semantics, and fallback response formatting remain Story 3.5.
5. Given a provider returns `provider_not_found`, when the service normalizes the operation result, then the service treats it as a stable empty result set for the current operation instead of exposing a provider failure as raw output.
6. Given a provider returns a sanitized query error other than not-found, when the service normalizes the operation result, then the service returns a provider-neutral error result containing only `CodeIndexLastError` allowlisted data and does not update index metadata in this story.
7. Given provider nodes carry Story 3.1 `ProviderCodeLocation.internal_path`, when Story 3.2 maps provider results into service DTOs, then it may carry only workspace-relative/internal path candidates marked as not external-user-safe; it must not implement `viking://resources/...` URI mapping, path redaction matrix, snippet budgets, call-chain budgets, impact budgets, or output character budgets, which remain Story 3.3.
8. Given Story 3.2 is internal service-layer scope, when implementation is complete, then it does not create `/api/v1/code-intelligence/*` routes, stable `ov code` commands, trusted `ov codegraph` commands, MCP tools, Vikingbot tools/router changes, fallback contract productization, or changes to existing AST `/api/v1/code/outline|search|expand`.
9. Given Story 3.1 and Epic 2 behavior are done, when tests run, then new service tests cover ready operations, non-ready no-provider-call behavior, provider not-found empty results, provider error sanitization, DTO strictness, and unchanged provider/index-service regressions.

## Tasks / Subtasks

- [x] Add internal service DTOs for stable operations (AC: 2, 3, 5, 6, 7)
  - [x] Add provider-neutral operation enum/literals for exactly `symbols`、`definition`、`callers`、`callees`、`impact`; do not expose provider package types as the service caller contract.
  - [x] Add strict Pydantic V2 DTOs with `extra="forbid"` for request/result/evidence/edge shapes, either in `openviking/codeint/service.py` or an intentionally small shared model location.
  - [x] Include service result fields needed by later surfaces: operation, provider, resource URI, index status, status/outcome, nodes, edges, node count, edge count, filtered count, checked timestamp, `last_error`, and a minimal readiness/status payload when not ready.
  - [x] Mark any path candidate field as internal/workspace-relative and not external-user-safe. Do not add `uri` or `viking://resources/...` output in this story.
  - [x] Do not store raw provider JSON or provider-native metadata beyond the already allowlisted scalar `provider_metadata` copied from `ProviderQueryResult`.
- [x] Implement `CodeIntelligenceService` as the service-layer orchestrator (AC: 1, 2, 4, 5, 6)
  - [x] Add `openviking/codeint/service.py` with constructor dependencies `CodeIndexService` and `CodeIntelligenceProvider`.
  - [x] Resolve layout with `CodeIndexService.resolve_workspace(resource_uri, account_id=...)`.
  - [x] Read readiness with `CodeIndexService.read_query_readiness(layout, operation=...)` before any provider call.
  - [x] For non-ready statuses, return a minimal not-ready service result and do not call provider.
  - [x] For ready statuses, build `ProviderQueryRequest(code_index_root=index_service.code_index_root, workspace_path=layout.active_workspace, ...)` from service request fields and call only the matching provider protocol method.
  - [x] Convert `ProviderQueryResult` nodes/edges/counts/filtered count/checked timestamp into service DTOs without copying raw provider output.
  - [x] Normalize `last_error.code == "provider_not_found"` to an OK empty result set for the current operation.
  - [x] Normalize other provider errors to service error result with sanitized `CodeIndexLastError`; do not write metadata or mark the index failed here.
- [x] Preserve existing lifecycle and provider boundaries (AC: 1, 4, 8)
  - [x] Do not modify `CodegraphProvider` command execution/parsing unless a Story 3.1 regression is discovered and covered by tests.
  - [x] Do not make `CodeIndexService.read_query_readiness(...)` call provider commands, snapshot materialization, build lifecycle, or resource reindex.
  - [x] Do not call `CodeIndexBuildLifecycle` from query/service operations.
  - [x] Do not modify `ResourceService.add_resource(...)` semantics for Story 3.2.
  - [x] Do not create server routers, CLI commands, MCP schemas, Bot tools, or AST `/api/v1/code/*` changes.
- [x] Add focused service tests (AC: 2, 3, 4, 5, 6, 7, 9)
  - [x] Add `tests/codeint/test_service.py` with fake provider and ready/non-ready metadata fixtures.
  - [x] Assert each operation calls exactly one matching provider method for ready metadata and passes `layout.active_workspace` plus `index_service.code_index_root`.
  - [x] Assert `missing`、`building`、`stale`、`failed`、`incompatible` return not-ready/minimal status and provider call count stays zero.
  - [x] Assert provider `provider_not_found` becomes an OK empty result set.
  - [x] Assert provider query errors carry only sanitized `CodeIndexLastError` fields and unsafe strings are absent.
  - [x] Assert DTOs forbid unknown fields and do not expose raw provider JSON/stdout/stderr/workspace/index path fields.
  - [x] Keep Story 3.1 provider query tests and Epic 2 index-service/readiness tests green.
- [x] Export only the stable internal service boundary (AC: 3, 8)
  - [x] Update `openviking/codeint/__init__.py` only if needed to export `CodeIntelligenceService` and service DTOs.
  - [x] Keep `openviking/codeint/providers/__init__.py` as the provider-boundary export; do not force upper consumers to import `CodegraphProvider` directly.
  - [x] Avoid new dependencies. Use stdlib, existing Pydantic V2 patterns, and existing code-intelligence modules.
- [x] Review Follow-ups (AI)
  - [x] [AI-Review][LOW] Remove extra blank line at EOF from `openviking/codeint/service.py` and verify no whitespace diagnostics for the untracked-file equivalent diff check.

## Dev Notes

### Scope Boundary

- Story 3.2 owns the internal stable code operations/service layer only.
- In scope:
  - internal `CodeIntelligenceService`;
  - service-level provider-neutral DTOs for `symbols`、`definition`、`callers`、`callees`、`impact`;
  - readiness gating that uses only `ready` indexes;
  - translation from Story 3.1 provider DTOs to service DTOs;
  - focused unit tests for the internal service contract.
- Out of scope:
  - HTTP `/api/v1/code-intelligence/*` routes and request/response schemas (Story 3.4);
  - full fallback contract, suggested fallback tools, warning logs, telemetry fields, and metadata mutation on query failure (Story 3.5 / Epic 5);
  - service-level `viking://resources/...` path mapping, redaction matrix, snippet/call-chain/impact budgets, and output character budgets (Story 3.3);
  - stable CLI, trusted native CLI, MCP, Vikingbot tools/router, Bot `qa_readonly` allowlist changes (Epic 4);
  - Codegraph-backed `references` and `outline`;
  - query-time indexing, rebuild, waiting, or lifecycle mutation.

### Current Code State From Epic 2 And Story 3.1

- `openviking/codeint/models.py` defines strict provider-neutral lifecycle/status models:
  - `CodeIntelligenceConfig(enabled=False, provider="codegraph", build_on_add_resource=True, wait=True)`;
  - `CodeIndexStatus`: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `CodeIndexLastError`, `CodeIndexFallback`, `InternalCodeIndexMetadata`, `ExternalCodeIndexStatus`;
  - sanitizers for terminal/stale metadata and external status allowlists.
- `openviking/codeint/index_service.py` is the query-readiness and workspace authority:
  - derives `<storage.workspace>/code_indexes`;
  - resolves `<account>/<resource>/active/workspace`, `builds/`, `metadata.json`, and `build.lock`;
  - validates ready metadata requires `active/workspace`, `active/workspace/.codegraph`, and `source_fingerprint`;
  - exposes `read_query_readiness(layout, operation=...)` for future stable query services;
  - returns fallback-style readiness metadata for non-ready states without provider calls.
- `openviking/codeint/lifecycle.py` owns build-only behavior:
  - materializes source snapshots from VikingFS;
  - calls provider build in `asyncio.to_thread(...)`;
  - promotes ready staging workspace to active;
  - marks changed ready indexes stale before rebuild;
  - waits under lock contention only when lifecycle wait policy asks for terminal build status.
- `openviking/codeint/providers/base.py` now defines Story 3.1 provider query protocol:
  - `ProviderQueryOperation` for `symbols`, `definition`, `callers`, `callees`, `impact`;
  - `ProviderQueryRequest` with `code_index_root`, `workspace_path`, query/symbol/kind/limit/depth/include snippets;
  - `ProviderQueryResult` with normalized provider nodes, edges, counts, filtered count, provider-safe metadata, checked timestamp, and `last_error`;
  - `CodeIntelligenceProvider` protocol with `probe`, `build`, and five query methods. It intentionally does not define `status(...)`.
- `openviking/codeint/providers/codegraph.py` owns all Codegraph-native execution/parsing:
  - required capabilities include `status`, `symbols`, `definition`, `callers`, `callees`, `impact`;
  - supported Codegraph range is `>=1.2.0,<2.0.0`, schema/extraction version `"24"`;
  - query commands are `query -p <workspace> -j`, `callers -p <workspace> -j`, `callees -p <workspace> -j`, and `impact -p <workspace> -j`;
  - query methods reject staging `builds/<id>/workspace` and paths outside the OV-managed root;
  - provider errors are sanitized as allowlisted `CodeIndexLastError` codes and generic summaries.
- `tests/codeint/test_provider_codegraph_queries.py` verifies:
  - provider query DTOs forbid unknown fields;
  - provider protocol has no `status` method and `CodeIndexService.read_query_readiness` remains the status/readiness boundary;
  - command tuples, JSON fixture parsing, not-found, malformed JSON, invalid locations, staging workspace rejection, and outside-workspace rejection.

### Files To Create Or Update During Implementation

- Likely create:
  - `openviking/codeint/service.py`;
  - `tests/codeint/test_service.py`.
- Likely update:
  - `openviking/codeint/__init__.py` for intentional service exports.
- Update only if implementation evidence requires it:
  - `openviking/codeint/models.py` if service DTOs are shared there instead of `service.py`;
  - `openviking/codeint/providers/base.py` only for missing provider-neutral fields proven necessary by service tests.
- Do not modify for Story 3.2:
  - `openviking/server/routers/code_intelligence.py`;
  - any existing AST code API router for `/api/v1/code/outline|search|expand`;
  - `openviking/service/resource_service.py` add-resource lifecycle;
  - `openviking/codeint/lifecycle.py` build lifecycle;
  - Bot/MCP code under `bot/`;
  - Rust CLI surfaces under `crates/`;
  - stable CLI command modules.

### Existing File State To Preserve

- `openviking/codeint/__init__.py` currently exports lifecycle, index-service, status/config models, and snapshot helpers. Add service exports narrowly and preserve all existing `__all__` names.
- `openviking/codeint/providers/__init__.py` currently exports provider DTOs and `CodegraphProvider`. Story 3.2 service callers should not need this provider package unless they are wiring dependencies.
- `CodeIndexService.read_query_readiness(...)` currently maps non-ready statuses to safe readiness metadata. Use it as a read-only gate; do not turn it into fallback product response generation.
- `CodegraphProvider` already normalizes provider paths to workspace-relative `internal_path` candidates. Service DTOs can carry these internal candidates, but must not label them as user-safe URIs.
- `ResourceService.add_resource(...)` currently keeps `build_index` for semantic/vector indexing, runs code index lifecycle only after successful eligible imports, and returns sanitized code intelligence status. Do not change this for internal query service work.

### Previous Story Intelligence

- Story 2.1 established strict Pydantic V2 model style, provider-neutral config, status enums, and external DTO redaction. Reuse strict DTO patterns instead of loose dictionaries.
- Story 2.2 established provider probe/build isolation, Codegraph `1.2.0` support, extraction version `24`, command capability probing, and sanitized provider errors.
- Story 2.3 established OV-managed workspace/materialization/metadata primitives and ready metadata validation for `active/workspace/.codegraph`.
- Story 2.4 established add-resource lifecycle semantics and moved provider build off the event loop for wait=false background behavior. Query operations must not change that path.
- Story 2.5 centralized sanitized terminal status/warnings and safe admin warning logs. Service query errors should reuse `CodeIndexLastError` patterns and must not reintroduce raw paths/logs.
- Story 2.6 added wait/stale semantics and `CodeIndexService.read_query_readiness(...)`; Story 3.2 should build on it, not replace it.
- Story 3.1 added provider stable query DTOs and Codegraph fixture parsing; Story 3.2 should consume these provider DTOs and add the upper internal service contract without parsing Codegraph JSON again.
- Story 3.1 review follow-ups fixed invalid provider location numbers, staging workspace query rejection, not-found normalization, and JSON snippet text classification. Keep those regression tests green.

### Architecture And Contract Requirements

- V1 stable operation set is `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`; this story implements the five query operations in the internal service. `status` remains existing probe/readiness metadata unless a thin service helper delegates to `CodeIndexService.read_query_readiness(...)`.
- Query paths may use only `ready` indexes and must never build, rebuild, wait for, or refresh indexes.
- Provider-specific schema and CLI assumptions stay in `openviking/codeint/providers/codegraph.py` and provider tests.
- Upper layers must bind to OpenViking service DTOs, not Codegraph JSON, command flags, or SQLite schema.
- The service result contract must be provider-neutral and stable enough for Story 3.4 HTTP, Epic 4 CLI/MCP/Bot, and Story 3.5 fallback to consume later.
- Path mapping and budgets are intentionally deferred. Do not produce final user-visible code evidence in this story.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- The actionable source of truth for Story 3.2 is the current working tree and completed Story 2.1-2.6 / Story 3.1 artifacts, not older committed history.
- Current working tree contains many uncommitted Epic 2 and Story 3.1 files. Preserve those changes and do not revert unrelated modifications.

### Latest Technical Information

- No new package, SDK, framework, or external API is required for Story 3.2.
- No web documentation lookup is required because this story consumes repo-local provider DTOs and current local Codegraph adapter behavior.
- Keep tests fake-provider/fixture based. Normal CI must not require a real Codegraph binary for Story 3.2 service tests.

### Testing Requirements

Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py
uv run ruff check openviking/codeint tests/codeint
git diff --check
```

If service DTOs or typing are non-trivial, also run:

```bash
uv run mypy --follow-imports=skip openviking/codeint/service.py tests/codeint/test_service.py
```

If any HTTP route, CLI, MCP, Bot, or `ResourceService.add_resource(...)` behavior is touched unexpectedly, stop and re-scope before continuing; those surfaces are not Story 3.2.

Full broader regression from Story 3.1 remains useful when time allows:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py
```

### Project Structure Notes

- Keep internal service code under `openviking/codeint/`.
- Keep provider adapter concerns under `openviking/codeint/providers/`.
- Keep service tests under `tests/codeint/`.
- Do not add product docs, server router modules, CLI command modules, MCP schemas, or Bot tools for Story 3.2.
- No `project-context.md` persistent facts were present in the repository during story creation.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 3.2]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Provider Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/provider-adapter.md#Protocol]
- [Source: _bmad-output/specs/spec-codegraph-integration/implementation-plan.md#Phase 2: Stable Code Intelligence API]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Path Mapping]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#3-provider-backend-and-v1-operation-scope]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: docs/agent-memory/log/2026-07-08-provider-stable-query-protocol.md]
- [Source: _bmad-output/implementation-artifacts/3-1-expand-provider-protocol-for-stable-queries.md#Dev Notes]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/index_service.py#CodeIndexService.read_query_readiness]
- [Source: openviking/codeint/providers/base.py]
- [Source: openviking/codeint/providers/codegraph.py]
- [Source: tests/codeint/test_provider_codegraph_queries.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- TDD red: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py` failed on missing `CodeIntelligenceService` export before implementation.
- Focused service validation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py` -> 13 passed.
- Required Story 3.2 regression set: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py` -> 66 passed.
- Story 3.1 broader code-intelligence regression: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` -> 105 passed.
- Lint: `uv run ruff check openviking/codeint tests/codeint` -> passed.
- Typing: `uv run mypy --follow-imports=skip openviking/codeint/service.py tests/codeint/test_service.py` -> passed.
- Whitespace: `git diff --check` -> passed.
- Full suite attempt: `uv run pytest -q -p no:cacheprovider -o addopts=''` blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`; no Story 3.2 failure observed.
- Broader `tests` attempt excluding `tests/oc2ov_test`: blocked during collection by unrelated missing optional dependencies `psutil` and `google.genai`; no Story 3.2 failure observed.
- Review follow-up red check: `git diff --check --no-index /dev/null openviking/codeint/service.py` reported `openviking/codeint/service.py:357: new blank line at EOF.`
- Review follow-up validation: `git diff --check --no-index /dev/null openviking/codeint/service.py` produced no whitespace diagnostics after the fix; raw `--no-index` comparison exits 1 because the file differs from `/dev/null`, so an additional empty-diagnostics wrapper check passed.
- Review follow-up whitespace validation: `git diff --check` -> passed.
- Review follow-up lint validation: `uv run ruff check openviking/codeint/service.py` -> passed.
- No tests rerun for the review follow-up because the change only removed EOF whitespace and did not alter Python logic or imports.
- Code-review closeout approval: second-round BMAD review verdict `Approve`, total issues 0; accepted verification evidence was targeted pytest 66 passed, ruff passed, mypy passed, `git diff --check` passed, and untracked `service.py` whitespace check no diagnostics.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 3.2 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses current repository implementation and completed Epic 2 / Story 3.1 artifacts as source-of-truth context.
- Implemented strict internal service DTOs in `openviking/codeint/service.py`: stable operation enum, request/result, node, edge, and internal path location shapes with `extra="forbid"`.
- Implemented `CodeIntelligenceService` readiness-gated orchestration: resolves managed workspace, calls `read_query_readiness(...)`, invokes exactly one matching provider method only for `ready`, maps provider DTOs, normalizes `provider_not_found` to empty OK, and sanitizes other query errors without metadata mutation.
- Preserved Story 3.2 boundaries: no HTTP, CLI, MCP, Bot, AST API, lifecycle, `ResourceService.add_resource(...)`, or Codegraph native parsing changes.
- Added focused fake-provider service tests covering ready operations, non-ready no-provider-call behavior, not-found normalization, sanitized query errors, DTO strictness, and unsafe path/output absence.
- ✅ Resolved review finding [LOW]: removed the extra blank line at EOF in `openviking/codeint/service.py`; no behavior changed.
- Clean second-round BMAD code-review approval closeout recorded; Story 3.2 marked done with no product code changes.

### File List

- `_bmad-output/implementation-artifacts/3-2-implement-stable-code-operations.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `openviking/codeint/__init__.py`
- `openviking/codeint/service.py`
- `tests/codeint/test_service.py`

### Change Log

- 2026-07-08: Created Story 3.2 with internal stable code operations/service-layer scope and status `ready-for-dev`.
- 2026-07-08: Implemented internal stable code operations service, service DTO exports, focused tests, and marked Story 3.2 ready for review.
- 2026-07-08: Addressed code review finding - removed extra EOF blank line in `openviking/codeint/service.py`; Story 3.2 remains ready for review.
- 2026-07-08: Closed Story 3.2 after clean second-round BMAD code-review approval; marked story and sprint tracking done.

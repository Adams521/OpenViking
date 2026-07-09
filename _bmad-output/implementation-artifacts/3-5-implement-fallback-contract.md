---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 3.5: Implement Fallback Contract

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 Code Intelligence client，
我希望在 code intelligence 不可用、未就绪或 provider 查询失败时收到稳定、可机读、脱敏的 fallback metadata 和 warning，
以便上层调用方可以一致地降级到 OpenViking search/read/grep，而不会看到 provider stack trace、本地路径或内部 workspace 细节。

## Acceptance Criteria

1. Given index status is `missing`, `building`, `stale`, `failed`, or `incompatible`, when any Code Intelligence operation (`symbols`, `definition`, `callers`, `callees`, `impact`) runs, then the service returns a provider-neutral fallback result with no provider call, no wait, no build/rebuild, no stale evidence, and no lifecycle metadata mutation.
2. Given a non-ready fallback result is returned, when the result is serialized through HTTP or consumed directly from `CodeIntelligenceService`, then `CodeOperationResult.status` is `fallback`, `nodes` and `edges` are empty, `fallback.reason` is stable, and `warnings` contains only user-safe fallback copy.
3. Given non-ready statuses map to reasons, when fallback is generated, then mappings are exactly: `missing -> code_index_missing`, `building -> code_index_building`, `stale -> code_index_stale`, `failed -> code_index_failed`, and `incompatible -> provider_incompatible`.
4. Given provider query failure occurs against a previously `ready` index, when the provider returns a sanitized `last_error` other than `provider_not_found`, then the current operation returns `status=fallback` with reason `provider_query_failed`, empty evidence, sanitized `last_error`, safe `warnings`, and no raw provider output.
5. Given provider returns `provider_not_found`, when the operation is `definition`, `symbols`, `callers`, `callees`, or `impact`, then existing Story 3.2 behavior is preserved: the service returns `status=ok` with an empty result set, not fallback.
6. Given fallback or warning fields are returned, when any response is converted with `model_dump(mode="json", exclude_none=True)` or through `/api/v1/code-intelligence/*`, then no field contains stack traces, raw stdout/stderr, provider-native JSON, `.codegraph`, workspace/index paths, temp upload paths, source checkout paths, or absolute local paths.
7. Given `/api/v1/code-intelligence/*` endpoints serialize fallback, when HTTP returns the standard OpenViking envelope, then the outer envelope remains `status="ok"` for a successfully handled request and the inner code intelligence result carries `status="fallback"`.
8. Given Story 3.5 owns fallback contract only, when implementation is complete, then it does not add stable CLI, trusted native CLI, MCP tools, Vikingbot tools/router, Bot `qa_readonly` allowlist changes, new telemetry/admin status endpoints, Codegraph-backed `references`/`outline`, query-time indexing, rebuild, or broad observability features.

## Tasks / Subtasks

- [x] Add explicit operation fallback DTO support (AC: 2, 3, 6, 7)
  - [x] Add `FALLBACK = "fallback"` to `CodeOperationStatus` in `openviking/codeint/service.py`.
  - [x] Add top-level `fallback: CodeIndexFallback | None` and `warnings: list[str]` to `CodeOperationResult`.
  - [x] Keep `readiness: ExternalCodeIndexStatus | None` if useful for compatibility, but clients must not have to inspect nested `readiness.fallback` to detect operation fallback.
  - [x] Reuse `CodeIndexFallback(mode="openviking_search_read", reason=..., operation=...)`; do not introduce Epic 4 tool routing fields or CLI/MCP/Bot-specific suggested tool names.
  - [x] If `CodeOperationStatus.NOT_READY` remains for compatibility, ensure Story 3.5 code paths no longer return it for V1 non-ready query results.
- [x] Implement non-ready status fallback behavior in `CodeIntelligenceService` (AC: 1, 2, 3, 6)
  - [x] Update `_not_ready_result(...)` so `missing`, `building`, `stale`, `failed`, and `incompatible` all return `CodeOperationStatus.FALLBACK`.
  - [x] Preserve current no-provider-call behavior for non-ready statuses.
  - [x] Preserve current no-wait/no-build/no-rebuild behavior; query code must not call `CodeIndexBuildLifecycle`, snapshot materialization, resource reindex, provider `probe`, or provider `build`.
  - [x] Preserve metadata immutability for non-ready query fallback; the query path reads readiness only.
  - [x] For `stale`, return fallback only and never return stale code evidence.
  - [x] For `failed` and `incompatible`, include only sanitized `last_error`, safe provider/version/schema/capability fields already allowed by `ExternalCodeIndexStatus`, and generic user warning copy.
- [x] Implement provider-query-error fallback behavior (AC: 4, 5, 6)
  - [x] In `_from_provider_result(...)`, keep `last_error.code == "provider_not_found"` as OK empty result.
  - [x] For any other provider `last_error` or provider non-ready/error result after a ready readiness gate, return `status=fallback` instead of `status=error`.
  - [x] Use `sanitize_code_index_last_error(...)` or an equivalent allowlist sanitizer before assigning `last_error`.
  - [x] Set fallback reason to `provider_query_failed` for query failures unless a safer, already-allowlisted provider failure reason is explicitly justified in tests.
  - [x] Do not copy raw provider stdout/stderr, command tuples, raw JSON, path-bearing provider metadata, or stack traces into `last_error`, `warnings`, `fallback`, or `provider_metadata`.
  - [x] Do not add broad telemetry/admin status. If an existing local logger is used, log only sanitized code/reason/resource URI/operation/status fields and do not create a new telemetry pipeline.
- [x] Keep HTTP serialization aligned with the service contract (AC: 6, 7, 8)
  - [x] `openviking/server/routers/code_intelligence.py` should continue calling the shared `CodeIntelligenceService`; the router must not duplicate fallback state mapping or parse provider-native output.
  - [x] Ensure HTTP operation endpoints serialize top-level `fallback` and `warnings` from `CodeOperationResult`.
  - [x] Keep the standard `Response(status="ok", result=...)` envelope for handled fallback responses.
  - [x] Keep validation failures as structured `INVALID_ARGUMENT`; this story does not change invalid request behavior from Story 3.4.
  - [x] Do not add `/api/v1/code-intelligence/references`, `/outline`, `/api/v1/code/*` changes, raw native exec, CLI, MCP, or Bot routes.
- [x] Add focused service and HTTP regression tests (AC: 1, 2, 3, 4, 5, 6, 7, 8)
  - [x] Extend `tests/codeint/test_service.py` to assert each non-ready status maps to `status=fallback`, the expected reason, empty evidence, safe warning text, no provider calls, and unchanged metadata.
  - [x] Extend service tests for provider query failure to assert fallback instead of error, sanitized `last_error`, empty evidence, safe warnings, and no metadata mutation unless a narrowly scoped sanitized metadata update is intentionally implemented.
  - [x] Preserve or add a service test proving `provider_not_found` remains OK empty result.
  - [x] Extend `tests/server/test_api_code_intelligence.py` to assert HTTP operation fallback serializes as outer `status="ok"` and inner `result.status="fallback"`.
  - [x] Add redaction assertions on fallback responses that reject forbidden markers such as internal workspace/index field names, provider native output labels, stack trace labels, and path-bearing metadata.
  - [x] Keep existing tests for strict request validation, successful safe evidence serialization, and AST `/api/v1/code/*` compatibility green.
- [x] Preserve story boundaries and records (AC: 8)
  - [x] Do not modify completed Story 3.1/3.2/3.3/3.4 artifacts or implementation history except as required by the current product code changes for Story 3.5.
  - [x] Do not touch unrelated working-tree changes, and do not revert/reset/checkout any file.
  - [x] Update this story's Dev Agent Record, File List, Change Log, and sprint tracking only after implementation/review.

## Dev Notes

### Scope Boundary

- Story 3.5 owns the stable fallback contract for Code Intelligence V1 query operations.
- In scope:
  - operation-level fallback result shape for non-ready statuses and provider query failures;
  - stable fallback reason mapping;
  - user-safe warning copy;
  - sanitization of fallback fields and provider errors;
  - HTTP serialization of the service result without router-level provider logic;
  - focused service and HTTP tests.
- Out of scope:
  - stable `ov code` CLI and trusted `ov codegraph` CLI (Epic 4);
  - MCP tools and Vikingbot tools/router/`qa_readonly` allowlist (Epic 4);
  - telemetry collectors, admin status dashboards, Studio UI, or broad observability (Epic 5);
  - reindex/stale rebuild lifecycle changes (Epic 5);
  - Codegraph-backed `references` or `outline`;
  - query-time build/rebuild/wait behavior;
  - changing existing AST `/api/v1/code/outline|search|expand`.

### Expected Contract Shape

Use the existing OpenViking HTTP envelope, but make the inner Code Intelligence result explicitly fallback:

```json
{
  "status": "ok",
  "result": {
    "operation": "callers",
    "provider": "codegraph",
    "resource_uri": "viking://resources/demo",
    "index_status": "stale",
    "status": "fallback",
    "nodes": [],
    "edges": [],
    "node_count": 0,
    "edge_count": 0,
    "fallback": {
      "mode": "openviking_search_read",
      "reason": "code_index_stale",
      "operation": "callers"
    },
    "warnings": [
      "Code graph intelligence is unavailable for this resource; OpenViking search/read fallback is available."
    ]
  }
}
```

Do not include Epic 4 routing fields such as concrete CLI/MCP/Bot tool names in this story's fallback DTO. The fallback contract can name the general mode `openviking_search_read`; future surfaces decide how to route.

### Current Code State To Preserve

- `openviking/codeint/service.py`
  - Defines `CodeOperation` for `symbols`, `definition`, `callers`, `callees`, and `impact`.
  - Defines `CodeOperationStatus` currently as `ok`, `not_ready`, and `error`.
  - `CodeIntelligenceService.query(...)` validates strict resource URI, resolves the OV-managed workspace, reads readiness, calls provider methods only when readiness is `ready`, maps provider DTOs through service-level path mapping, and enforces budgets.
  - `_not_ready_result(...)` currently returns `status=not_ready` with nested `readiness`; Story 3.5 should turn this into the final `fallback` contract.
  - Provider query errors currently return `status=error`; Story 3.5 should convert non-`provider_not_found` query failures into sanitized fallback for the current request.
  - Existing path-mapping and provider scalar/snippet/metadata redaction from Story 3.3 must remain intact.
- `openviking/codeint/models.py`
  - Defines `CodeIndexStatus`, `CodeIndexFallback`, `CodeIndexLastError`, `ExternalCodeIndexStatus`, and sanitizers.
  - `sanitize_code_index_status(...)` already produces safe warning behavior for terminal/stale statuses.
  - Keep `InternalCodeIndexMetadata` and `ExternalCodeIndexStatus` separated; do not expose `workspace_path` or `index_path`.
- `openviking/codeint/index_service.py`
  - `read_query_readiness(...)` is the status/readiness authority and already maps lifecycle states to `CodeIndexFallback(mode="openviking_search_read", reason=..., operation=...)`.
  - Queries must keep using this read-only boundary and must not trigger lifecycle mutations.
- `openviking/server/routers/code_intelligence.py`
  - Uses strict Pydantic V2 request models and `ConfigDict(extra="forbid")`.
  - Calls shared `CodeIntelligenceService` methods and serializes DTOs with `model_dump(mode="json", exclude_none=True)`.
  - Status endpoint reads `CodeIndexService.read_query_readiness(...)` directly; operation endpoints call the service.
  - Keep router scope HTTP-only and avoid provider-native parsing.
- `tests/codeint/test_service.py`
  - Already covers ready operation mapping, non-ready no-provider-call behavior, provider-not-found empty OK, sanitized provider query errors, strict DTOs, URI validation, path redaction, snippet/node/result budgets, and provider metadata filtering.
  - Update expectations from `not_ready` / `error` to `fallback` only where Story 3.5 changes the contract.
- `tests/server/test_api_code_intelligence.py`
  - Already covers all V1 HTTP endpoints, status readiness boundary, request validation, invalid URI redaction, safe serialization, and namespace limits.
  - Replace the Story 3.4 test that intentionally preserved non-ready-without-productization with final Story 3.5 fallback assertions.

### Current Files Likely To Update During Implementation

- Likely update:
  - `openviking/codeint/service.py`
  - `openviking/codeint/models.py` if a shared fallback helper or warning constant belongs with status models
  - `openviking/codeint/__init__.py` if new DTOs/helpers are intentionally exported
  - `tests/codeint/test_service.py`
  - `tests/server/test_api_code_intelligence.py`
- Update only if implementation evidence requires it:
  - `openviking/codeint/index_service.py` for small helper reuse only; do not change readiness semantics.
  - `openviking/server/routers/code_intelligence.py` only if serialization needs explicit fallback/warning handling.
- Do not modify for Story 3.5:
  - `openviking/codeint/providers/codegraph.py` unless a provider-error normalization regression is directly uncovered and covered by provider tests.
  - `openviking/codeint/lifecycle.py`, `snapshot.py`, or `resource_service.py` lifecycle behavior.
  - existing AST `openviking/server/routers/code.py`.
  - CLI, MCP, Vikingbot, or Rust CLI surfaces.
  - completed Story 3.1/3.2/3.3/3.4 artifacts.

### Previous Story Intelligence

- Story 3.1 kept Codegraph-native command execution, JSON parsing, version/schema assumptions, and provider error normalization inside `openviking/codeint/providers/codegraph.py`. Story 3.5 must not parse provider-native output above that boundary.
- Story 3.2 introduced `CodeIntelligenceService` and locked the rule that non-ready indexes do not call the provider, wait, build, rebuild, or mutate metadata. Story 3.5 changes the external outcome from `not_ready`/`error` to `fallback`; it must preserve the no-side-effect behavior.
- Story 3.3 made successful evidence user-safe through `viking://resources/...` URIs, resource-relative paths, redaction, snippet/call-chain/impact/result budgets, and provider metadata filtering. Story 3.5 must apply the same safety mindset to fallback/warning/error fields.
- Story 3.4 added `/api/v1/code-intelligence/*` HTTP endpoints and intentionally deferred fallback productization. Story 3.5 completes that deferred contract while keeping the existing AST `/api/v1/code/*` routes unchanged.
- Completed Epic 2 stories established `missing`, `building`, `ready`, `stale`, `failed`, and `incompatible` metadata, warning sanitization for lifecycle failures, OV-managed workspaces, and `CodeIndexService.read_query_readiness(...)`.
- The current worktree contains many uncommitted Epic 2 and Epic 3 changes. Treat current files as source of truth and do not revert unrelated modifications.

### Architecture And Contract Requirements

- Query paths may use only `ready` indexes and must never build, rebuild, wait for, or refresh indexes.
- Non-ready statuses return fallback/status metadata; `stale` never returns stale evidence in V1.
- Fallback warnings must be short, user-safe, and free of absolute paths, provider stack traces, raw stderr/stdout, and internal workspace/index markers.
- External status and operation DTOs must stay allowlist-based. Internal metadata may contain service-only paths, but HTTP/MCP/Bot/stable CLI JSON must not.
- Provider-specific schema and CLI assumptions stay inside provider adapters.
- Codegraph-backed `references` and `outline` remain deferred; existing AST `/api/v1/code/outline|search|expand` remains compatible.
- Native Codegraph execution remains trusted-local CLI only and is not part of this story.

### Latest Technical Information

- No new package, SDK, framework, external service, or dependency is required.
- Repository dependency bounds currently include `fastapi>=0.128.0` and `pydantic>=2.0.0` in `pyproject.toml`.
- Official FastAPI docs reviewed through Context7 on 2026-07-09 confirm current patterns for Pydantic request body/query validation and `run_in_threadpool` for blocking synchronous calls from async routes.
- Official Pydantic V2 docs reviewed through Context7 on 2026-07-09 confirm `ConfigDict(extra="forbid")`, `Field(...)` constraints, and `model_dump(mode="json", exclude_none=True)` remain appropriate for strict DTO validation and safe JSON-compatible serialization.

### Testing Requirements

Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py tests/codeint/test_models.py tests/codeint/test_index_service.py tests/codeint/test_path_mapping.py tests/server/test_api_code_intelligence.py tests/server/test_api_code.py
uv run ruff check openviking/codeint openviking/server/routers/code_intelligence.py tests/codeint tests/server/test_api_code_intelligence.py
git diff --check
```

If service DTO typing or router serialization changes are non-trivial, also run:

```bash
uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/models.py openviking/server/routers/code_intelligence.py tests/codeint/test_service.py tests/server/test_api_code_intelligence.py
```

Useful broader regression when time allows:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_code_intelligence.py tests/server/test_api_code.py
```

Known broader-suite caveats from completed Story 3.2/3.3/3.4:

- Full `uv run pytest -q -p no:cacheprovider -o addopts=''` was previously blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`.
- Broader `tests` excluding `tests/oc2ov_test` was previously blocked by unrelated missing optional dependencies `psutil` and `google.genai`.

### Project Structure Notes

- Keep the fallback contract under `openviking/codeint/`.
- Keep HTTP route code under `openviking/server/routers/code_intelligence.py`.
- Keep focused unit tests under `tests/codeint/` and HTTP tests under `tests/server/`.
- No `project-context.md` persistent facts were present in the repository during story creation.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 3.5]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#State Machine]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Query Interaction]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Failure Behavior]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Redaction Tests]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Redaction test matrix]
- [Source: _bmad-output/implementation-artifacts/3-1-expand-provider-protocol-for-stable-queries.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-2-implement-stable-code-operations.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-3-enforce-path-mapping-redaction-and-budgets.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-4-add-code-intelligence-http-api.md#Dev Notes]
- [Source: openviking/codeint/service.py]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/index_service.py#CodeIndexService.read_query_readiness]
- [Source: openviking/codeint/path_mapping.py]
- [Source: openviking/server/routers/code_intelligence.py]
- [Source: tests/codeint/test_service.py]
- [Source: tests/server/test_api_code_intelligence.py]
- [Source: Context7 /fastapi/fastapi docs reviewed 2026-07-09]
- [Source: Context7 /pydantic/pydantic docs reviewed 2026-07-09]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Implementation Plan

- Lock Story 3.5 behavior with service and HTTP regression tests before product changes.
- Add operation-level `fallback` and `warnings` to `CodeOperationResult` while preserving `readiness` and compatibility enum values.
- Convert non-ready readiness and provider query failures to `status=fallback` with stable reasons and sanitized error/warning fields.
- Keep router logic as shared-service serialization only; no provider-native parsing or new surfaces.

### Debug Log References

- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py::test_non_ready_statuses_return_operation_fallback_without_provider_call tests/codeint/test_service.py::test_provider_query_error_is_fallback_sanitized_and_does_not_mutate_metadata tests/server/test_api_code_intelligence.py::test_operation_fallback_serializes_ok_envelope_and_inner_fallback` - red phase failed with missing `CodeOperationStatus.FALLBACK`.
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py::test_non_ready_statuses_return_operation_fallback_without_provider_call tests/codeint/test_service.py::test_provider_query_error_is_fallback_sanitized_and_does_not_mutate_metadata tests/server/test_api_code_intelligence.py::test_operation_fallback_serializes_ok_envelope_and_inner_fallback` - green phase passed, 28 passed.
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py tests/server/test_api_code_intelligence.py` - 81 passed.
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py tests/codeint/test_models.py tests/codeint/test_index_service.py tests/codeint/test_path_mapping.py tests/server/test_api_code_intelligence.py tests/server/test_api_code.py` - 171 passed.
- `uv run ruff check openviking/codeint openviking/server/routers/code_intelligence.py tests/codeint tests/server/test_api_code_intelligence.py` - passed.
- `uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/models.py openviking/server/routers/code_intelligence.py tests/codeint/test_service.py tests/server/test_api_code_intelligence.py` - passed after explicit `TypeAlias` fix.
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_code_intelligence.py tests/server/test_api_code.py` - 153 passed.
- `git diff --check` - passed.
- `uv run pytest -q -p no:cacheprovider -o addopts=''` - blocked during collection by existing unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`.
- `uv run pytest -q -p no:cacheprovider -o addopts='' --ignore=tests/oc2ov_test` - blocked during collection by existing unrelated missing optional dependencies `psutil` and `google.genai`.
- Clean BMAD code-review closeout approval: Verdict `Approve`, Total Issues `0`; AC 1-8 covered with no Epic 4/Epic 5 scope crossing; focused pytest 171 passed, broader codeint/server pytest 153 passed, ruff passed, mypy passed, and `git diff --check` passed.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 3.5 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses current repository implementation and completed Epic 2 / Story 3.1 / Story 3.2 / Story 3.3 / Story 3.4 artifacts as source-of-truth context.
- Implemented operation-level fallback DTO fields and `CodeOperationStatus.FALLBACK`.
- Converted non-ready query readiness statuses to empty `status=fallback` operation results with exact reason mapping and safe warning copy.
- Converted provider query failures after a ready gate to `provider_query_failed` fallback while preserving `provider_not_found` as OK empty.
- Kept HTTP endpoints as service DTO serialization with outer OpenViking envelope `status="ok"` for handled fallback responses.
- Added service and HTTP tests for fallback mapping, redaction, no-provider-call behavior, provider error fallback, `provider_not_found` preservation, and namespace boundaries.
- Clean BMAD code-review approval closeout recorded with Verdict `Approve`, Total Issues `0`; Story 3.5 and Epic 3 tracking moved to `done` with no product code changes.

### File List

- `_bmad-output/implementation-artifacts/3-5-implement-fallback-contract.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `openviking/codeint/service.py`
- `tests/codeint/test_service.py`
- `tests/server/test_api_code_intelligence.py`

### Change Log

- 2026-07-09: Created Story 3.5 with fallback contract scope, non-ready/provider-error mapping, safe warning/redaction guardrails, Epic 4/Epic 5 boundary notes, focused validation plan, and status `ready-for-dev`.
- 2026-07-09: Implemented Story 3.5 fallback contract, service/HTTP regression coverage, validation evidence, and status `review`.
- 2026-07-09: Closed out clean BMAD code-review approval for Story 3.5 with Verdict `Approve`, Total Issues `0`, and moved Story 3.5 plus Epic 3 tracking to `done`.

## Senior Developer Review (AI)

### Review Date

2026-07-09

### Review Outcome

Approve

### Summary

- Story 3.5 clean review completed with Verdict `Approve` and Total Issues `0`.
- Review coverage confirmed Acceptance Criteria 1-8.
- No Epic 4 or Epic 5 scope crossing was identified; no product or test code was changed during closeout.

### Verification Evidence

- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py tests/codeint/test_models.py tests/codeint/test_index_service.py tests/codeint/test_path_mapping.py tests/server/test_api_code_intelligence.py tests/server/test_api_code.py` -> passed (`171 passed`).
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_code_intelligence.py tests/server/test_api_code.py` -> passed (`153 passed`).
- `uv run ruff check openviking/codeint openviking/server/routers/code_intelligence.py tests/codeint tests/server/test_api_code_intelligence.py` -> passed.
- `uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/models.py openviking/server/routers/code_intelligence.py tests/codeint/test_service.py tests/server/test_api_code_intelligence.py` -> passed.
- `git diff --check` -> passed.

---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 3.4: Add Code Intelligence HTTP API

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 OpenViking API client，
我希望通过 `/api/v1/code-intelligence/*` HTTP endpoints 调用稳定的 Code Intelligence V1 service contract，
以便代码智能可以被 HTTP clients 消费，同时不与现有 AST `/api/v1/code/outline|search|expand` API 冲突。

## Acceptance Criteria

1. Given current `/api/v1/code/outline`、`/api/v1/code/search`、`/api/v1/code/expand` exist, when Code Intelligence routes are registered, then those existing AST endpoints keep their current request shape, response shape, error behavior, and tests.
2. Given Code Intelligence HTTP V1 is requested, when routes are added, then the API exposes only the V1 namespace: `GET /api/v1/code-intelligence/status`, `POST /api/v1/code-intelligence/status`, `POST /api/v1/code-intelligence/symbols`, `POST /api/v1/code-intelligence/definition`, `POST /api/v1/code-intelligence/callers`, `POST /api/v1/code-intelligence/callees`, and `POST /api/v1/code-intelligence/impact`.
3. Given an endpoint receives a non-`viking://resources/...` URI, encoded slash/backslash, query/fragment URI, traversal-like segment, private `viking://user/.../resources/...` shape, unknown request field, invalid operation-specific required field, invalid limit, or invalid depth, when validation runs, then the API returns a structured `INVALID_ARGUMENT` response with a clear message and without echoing raw local paths, provider output, or the rejected unsafe URI.
4. Given a valid query operation request reaches the router, when the endpoint runs, then it calls the shared `CodeIntelligenceService` contract using `CodeOperationRequest` and never parses Codegraph-native JSON, calls Codegraph CLI directly, starts index build/rebuild, waits for build completion, or mutates code index metadata.
5. Given `status` is requested, when the endpoint runs, then it uses the existing readiness/status boundary (`CodeIndexService.read_query_readiness(...)` or a thin service helper around it), not a second status state machine or provider-native status parser.
6. Given service results contain mapped evidence from Story 3.3, when HTTP serializes the response, then it returns only provider-neutral, user-safe fields from `CodeOperationResult` / `ExternalCodeIndexStatus`; no `workspace_path`, `index_path`, `internal_path`, raw provider command tuple, raw stdout/stderr, `.codegraph`, OV data-dir path, temp upload path, source checkout path, or unmapped provider path appears in the HTTP JSON.
7. Given a non-ready index (`missing`, `building`, `stale`, `failed`, or `incompatible`) or a provider query error is returned by the service, when HTTP serializes it, then Story 3.4 preserves the existing service/readiness DTO outcome without productizing Story 3.5 fallback behavior, suggested tool routing, telemetry, or warning-log semantics.
8. Given Story 3.4 is HTTP-only scope, when implementation is complete, then it does not implement stable `ov code` CLI, trusted `ov codegraph` CLI, MCP tools, Vikingbot tools/router, Bot `qa_readonly` allowlist, Codegraph-backed `references`/`outline`, or fallback productization.

## Tasks / Subtasks

- [x] Add the HTTP router and register it (AC: 1, 2, 4, 8)
  - [x] Create `openviking/server/routers/code_intelligence.py` with `APIRouter(prefix="/api/v1/code-intelligence", tags=["code-intelligence"])`.
  - [x] Add only the V1 endpoints listed in AC2; do not add `/api/v1/code/*`, `references`, `outline`, raw native exec, CLI, MCP, or Bot surfaces.
  - [x] Update `openviking/server/routers/__init__.py` to export `code_intelligence_router`.
  - [x] Update `openviking/server/app.py` to include the new router adjacent to the existing `code_router`, while preserving the existing AST router registration.
- [x] Wire the router to the shared stable service contract (AC: 4, 5, 7)
  - [x] Prefer adding a narrow lazy `OpenVikingService.code_intelligence` property, or an equivalent dependency factory, that constructs `CodeIntelligenceService(index_service=CodeIndexService(config=self._config), provider=CodegraphProvider())` once per service instance.
  - [x] Keep `CodeIndexService` and `CodegraphProvider` wiring provider-neutral at the router boundary; router code must not call provider methods directly.
  - [x] For `symbols`, `definition`, `callers`, `callees`, and `impact`, construct `CodeOperationRequest` and call the matching `CodeIntelligenceService` method or `query(...)`.
  - [x] For `status`, resolve the workspace and call the existing readiness/status boundary. If a helper is added, it must be a thin wrapper and must not introduce a second status state machine.
  - [x] Run blocking service/provider work from a sync FastAPI path operation or via `fastapi.concurrency.run_in_threadpool`; provider queries may invoke sync CLI/file operations.
- [x] Add strict HTTP request/response DTOs (AC: 3, 6, 7)
  - [x] Define Pydantic V2 request models with `ConfigDict(extra="forbid")`.
  - [x] Validate `resource_uri` using existing `validate_strict_resource_uri(...)` before resolving workspaces or calling providers.
  - [x] Require `query` for `symbols`; require `symbol` for `definition`, `callers`, `callees`, and `impact`.
  - [x] Bound numeric inputs. At minimum: `limit >= 1`; callers/callees limits must not exceed `CodeEvidenceBudgetPolicy.max_call_chain_nodes`; impact limits must not exceed `CodeEvidenceBudgetPolicy.max_impact_nodes`; `depth >= 1` and bounded by an explicit router constant. If symbols/definition accept `limit`, add an explicit documented max and tests.
  - [x] Use existing `Response(status="ok", result=...)` envelope for successful service/readiness results and the app's existing validation/error handlers for bad input.
  - [x] Serialize Pydantic outputs with `model_dump(mode="json", exclude_none=True)` or equivalent; never serialize provider DTOs or internal metadata directly.
- [x] Preserve existing AST `/api/v1/code/*` behavior (AC: 1)
  - [x] Do not modify `openviking/server/routers/code.py` unless a test fixture/import needs a minimal compatibility-only adjustment.
  - [x] Keep current behavior where invalid AST local paths return an `"ok"` envelope with an `"Error:"` string, and permission errors are mapped by the global exception handler.
  - [x] Add a regression assertion in HTTP tests that `/api/v1/code/outline`, `/api/v1/code/search`, and `/api/v1/code/expand` still respond as before after the new router is registered.
- [x] Add focused HTTP tests (AC: 1, 2, 3, 4, 5, 6, 7)
  - [x] Add `tests/server/test_api_code_intelligence.py`.
  - [x] Use the existing in-process `client`, `service`, and `app` fixtures; fake or monkeypatch the code intelligence service so tests do not require a real Codegraph binary.
  - [x] Test every V1 endpoint path and method, including `GET` and `POST` status.
  - [x] Test query/symbol/depth/limit validation and unknown-field rejection returns structured `INVALID_ARGUMENT`.
  - [x] Test invalid resource URI shapes are rejected before service/provider calls and unsafe URI text is not echoed.
  - [x] Test successful operation response preserves safe `uri`, `relative_path`, node/edge counts, provider, status, and `filtered_count`.
  - [x] Test response JSON excludes `internal_path`, `workspace_path`, `index_path`, `.codegraph`, raw stdout/stderr, temp/upload/source-checkout paths, and provider-native metadata.
  - [x] Test non-ready readiness/status output is returned without invoking provider query methods and without adding Story 3.5 fallback productization.
  - [x] Include or run existing `tests/server/test_api_code.py` compatibility coverage.
- [x] Preserve story boundaries and records (AC: 7, 8)
  - [x] Do not modify completed Story 3.1/3.2/3.3 artifacts or implementations except as required by the new HTTP integration point.
  - [x] Do not modify product code outside server router registration, narrowly scoped service wiring, and focused tests.
  - [x] Update this story's Dev Agent Record, File List, Change Log, and sprint tracking only after implementation/review.

## Dev Notes

### Scope Boundary

- Story 3.4 owns the HTTP API surface for the already-created service contract.
- In scope:
  - HTTP router under `/api/v1/code-intelligence`;
  - request validation and response serialization for `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`;
  - dependency wiring from FastAPI/OpenVikingService to `CodeIntelligenceService`;
  - HTTP tests for validation, serialization, redaction, and AST route compatibility.
- Out of scope:
  - Codegraph provider protocol or JSON parsing changes from Story 3.1;
  - stable service operation semantics from Story 3.2 except a thin `status` helper if needed;
  - service-level path mapping/redaction/budgets from Story 3.3 except consuming its safe DTOs;
  - full fallback contract, suggested fallback tools, warning logs, telemetry fields, and status mutation on query failure (Story 3.5 / Epic 5);
  - stable CLI, trusted native CLI, MCP tools, Vikingbot tools/router, Bot `qa_readonly` allowlist changes (Epic 4);
  - Codegraph-backed `references` or `outline`;
  - query-time indexing, rebuild, waiting, stale evidence, or lifecycle mutation.

### Current Code State To Preserve

- `openviking/server/routers/code.py` currently owns AST-style endpoints:
  - `POST /api/v1/code/outline`;
  - `POST /api/v1/code/search`;
  - `POST /api/v1/code/expand`.
  These endpoints read from `service.fs`, return the standard `Response` envelope, and intentionally return `"Error:"` strings for local-path/empty-query/unsupported-content cases. Do not replace or route Code Intelligence through this module.
- `tests/server/test_api_code.py` already locks AST behavior for success, invalid local URI, permission-denied mapping, unsupported language, non-text content, search file cap, partial read failures, and expand missing symbol. Keep these tests green and use them as compatibility regression.
- `openviking/server/routers/__init__.py` currently exports `code_router` and all other routers via `__all__`. Add the new router export in the same pattern.
- `openviking/server/app.py` registers routers in `create_app(...)` around lines where `search_router` and `code_router` are included. Add `code_intelligence_router` there; do not change middleware, exception handlers, OAuth route setup, Studio mounting, or MCP mounting.
- `openviking/server/dependencies.py` exposes process-wide `get_service()` / `set_service(...)`. Prefer reusing this dependency rather than adding a new global singleton for code intelligence.
- `openviking/service/core.py` currently has no `code_intelligence` property or `_code_intelligence_service` cache. If adding one, keep it lazy and narrow; do not force Codegraph construction during base service initialization if tests or deployments do not use the HTTP code intelligence routes.
- `openviking/codeint/service.py` is synchronous and provider-neutral:
  - `CodeOperation` supports exactly `symbols`, `definition`, `callers`, `callees`, and `impact`.
  - `CodeOperationRequest` validates common fields with strict Pydantic DTOs, but operation-specific query/symbol requirements and HTTP limit/depth caps still need router-level validation.
  - `CodeIntelligenceService.query(...)` validates strict resource URI, resolves `active/workspace`, reads readiness, calls exactly one provider method only for `ready`, maps provider DTOs to user-safe nodes, enforces budgets, and preserves non-ready no-provider-call behavior.
  - Provider query errors return service `ERROR` results and do not mutate metadata; preserve this until Story 3.5.
- `openviking/codeint/path_mapping.py` provides:
  - `validate_strict_resource_uri(...)` for `viking://resources/...` only;
  - `CodeEvidenceBudgetPolicy(max_snippet_lines=120, max_call_chain_nodes=30, max_impact_nodes=50, max_result_chars=30000)`;
  - `MappedEvidenceLocation` without `internal_path`.
  Reuse these instead of reimplementing URI/path safety in the router.
- `openviking/codeint/models.py` provides `ExternalCodeIndexStatus`, `CodeIndexStatus`, `CodeIndexFallback`, and safe status sanitizers. Status endpoint output should be derived from these allowlisted DTOs.
- `openviking/codeint/index_service.py` is the workspace/readiness authority. `read_query_readiness(...)` returns `ExternalCodeIndexStatus` and never starts a build. Use this for status; do not call provider `status` directly from HTTP.
- `tests/codeint/test_service.py` and `tests/codeint/test_path_mapping.py` already cover service result redaction, strict URI validation, safe mapped locations, snippet/call-chain/impact budgets, serialized result budget, provider metadata filtering, provider-not-found empty OK result, non-ready no-provider-call behavior, and unsafe provider snippets. HTTP tests should verify serialization does not reintroduce unsafe fields.

### Suggested HTTP Contract For This Story

- Use existing global API envelope:

```json
{
  "status": "ok",
  "result": {
    "operation": "symbols",
    "provider": "codegraph",
    "resource_uri": "viking://resources/demo",
    "index_status": "ready",
    "status": "ok",
    "nodes": [],
    "edges": [],
    "node_count": 0,
    "edge_count": 0
  }
}
```

- For non-ready service results, keep the current service DTO shape (`status: "not_ready"`, `readiness.fallback`, `warnings`) rather than introducing Story 3.5's final external `status=fallback` contract.
- For validation failures, let FastAPI/Pydantic/global handlers return the standard `status="error"` envelope with `INVALID_ARGUMENT`.
- Do not expose internal `workspace_path` or trusted local workspace paths through HTTP. Trusted local workspace/exec belongs to Epic 4 CLI only.

### Previous Story Intelligence

- Story 3.1 added provider DTOs and Codegraph query parsing. HTTP must not parse Codegraph JSON, command flags, SQLite schema, stdout/stderr, or provider-native metadata; those stay in `openviking/codeint/providers/codegraph.py`.
- Story 3.2 added `CodeIntelligenceService` as the stable internal service. HTTP should consume that service and not duplicate readiness gating, provider dispatch, not-found normalization, or query-error sanitization.
- Story 3.3 converted successful service evidence to user-safe `viking://resources/...` URI plus resource-relative path and bounded snippets. HTTP serialization must not reintroduce `internal_path` or raw provider fields.
- Story 3.3 review follow-ups added scalar/metadata/snippet redaction, long URI rejection, and broader source-checkout path filtering. HTTP tests should include at least one response dump assertion proving these fields stay absent after JSON serialization.
- Completed Epic 2 stories established that query paths use only `ready` indexes and never build, wait, or mutate lifecycle metadata. Story 3.4 must preserve that behavior.
- Current worktree contains many uncommitted Epic 2 and Story 3.1/3.2/3.3 files. Treat current files as source of truth and do not revert unrelated modifications.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- The actionable source of truth for Story 3.4 is the current working tree plus completed Epic 2 and Story 3.1/3.2/3.3 artifacts, not older committed history.
- Recent work emphasizes strict readonly/resource boundaries, path redaction, lock/readiness correctness, event-loop non-blocking behavior, and targeted tests.

### Latest Technical Information

- No new package, SDK, framework, or external service is required.
- The repository currently declares `fastapi>=0.128.0` and `pydantic>=2.0.0` in `pyproject.toml`; use existing dependencies only.
- Official FastAPI docs reviewed via Context7 on 2026-07-09 confirm:
  - `APIRouter(prefix=..., dependencies=[Depends(...)])` is the current pattern for grouped routes.
  - Request bodies declared as Pydantic models are automatically parsed, validated, and included in generated OpenAPI schema.
  - Blocking synchronous path operations can be declared with `def`, or blocking calls can be run through FastAPI/Starlette threadpool helpers, to avoid blocking the event loop.
- Official Pydantic V2 docs reviewed via Context7 on 2026-07-09 confirm:
  - `ConfigDict(extra="forbid")` rejects unknown request fields with `extra_forbidden`;
  - `Field(...)` constraints such as `ge`/`le` produce validation errors;
  - `model_dump(mode="json", exclude_none=True)` is the appropriate serialization boundary for Pydantic models.

### Testing Requirements

Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/server/test_api_code.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py
uv run ruff check openviking/server/routers/code_intelligence.py openviking/server/app.py openviking/server/routers/__init__.py openviking/service/core.py tests/server/test_api_code_intelligence.py
git diff --check
```

If `OpenVikingService` service wiring or `CodeIntelligenceService` typing is non-trivial, also run:

```bash
uv run mypy --follow-imports=skip openviking/service/core.py openviking/server/routers/code_intelligence.py tests/server/test_api_code_intelligence.py
```

Useful broader regression when time allows:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py
```

Known broader-suite caveats from completed Story 3.2/3.3:

- Full `uv run pytest -q -p no:cacheprovider -o addopts=''` was previously blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`.
- Broader `tests` excluding `tests/oc2ov_test` was previously blocked by unrelated missing optional dependencies `psutil` and `google.genai`.

### Project Structure Notes

- Put HTTP route code in `openviking/server/routers/code_intelligence.py`.
- Keep service/query orchestration under `openviking/codeint/service.py` and provider parsing under `openviking/codeint/providers/`.
- Keep focused server API tests under `tests/server/`.
- Do not add product docs, CLI command modules, MCP schemas, Bot tools, or native Codegraph execution for Story 3.4.
- No `project-context.md` persistent facts were present in the repository during story creation.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 3.4]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#API Namespace]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Endpoint Namespace]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Request Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#URI Boundary]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Budgets]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Failure Behavior]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#8-existing-ast-api-compatibility]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Redaction test matrix]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: _bmad-output/implementation-artifacts/3-1-expand-provider-protocol-for-stable-queries.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-2-implement-stable-code-operations.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-3-enforce-path-mapping-redaction-and-budgets.md#Dev Notes]
- [Source: openviking/server/routers/code.py]
- [Source: openviking/server/routers/__init__.py]
- [Source: openviking/server/app.py]
- [Source: openviking/server/dependencies.py]
- [Source: openviking/server/models.py]
- [Source: openviking/service/core.py]
- [Source: openviking/codeint/service.py]
- [Source: openviking/codeint/path_mapping.py]
- [Source: openviking/codeint/index_service.py#CodeIndexService.read_query_readiness]
- [Source: openviking/codeint/models.py#ExternalCodeIndexStatus]
- [Source: tests/server/test_api_code.py]
- [Source: tests/server/conftest.py]
- [Source: tests/codeint/test_service.py]
- [Source: tests/codeint/test_path_mapping.py]
- [Source: Context7 /fastapi/fastapi docs reviewed 2026-07-09]
- [Source: Context7 /pydantic/pydantic docs reviewed 2026-07-09]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- TDD red: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/server/test_api_code.py` failed as expected with 25 new Code Intelligence HTTP tests returning 404 before router implementation; existing AST tests passed.
- Required focused validation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/server/test_api_code.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` -> 118 passed.
- Broader codeint regression: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py` -> 123 passed.
- Lint/static checks: `uv run ruff check openviking/server/routers/code_intelligence.py openviking/server/app.py openviking/server/routers/__init__.py openviking/service/core.py tests/server/test_api_code_intelligence.py` -> passed; `uv run mypy --follow-imports=skip openviking/service/core.py openviking/server/routers/code_intelligence.py tests/server/test_api_code_intelligence.py` -> passed; `git diff --check` -> passed.
- BMAD code-review closeout approval: Verdict Approve, Total Issues 0; focused HTTP/API tests 118 passed, broader codeint regression 123 passed, ruff passed, mypy passed, and `git diff --check` passed.
- Full suite attempt: `uv run pytest -q -p no:cacheprovider -o addopts=''` blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`.
- Full suite minus oc2ov attempt: `uv run pytest -q -p no:cacheprovider -o addopts='' --ignore=tests/oc2ov_test` blocked during collection by unrelated missing optional dependencies `psutil` and `google.genai`.

### Implementation Plan

- Add a dedicated `/api/v1/code-intelligence` router and keep the existing AST `/api/v1/code/*` router untouched.
- Use strict Pydantic V2 request DTOs plus `validate_strict_resource_uri(...)` at the HTTP boundary before service/provider access.
- Add lazy `OpenVikingService.code_intelligence` construction so Codegraph-backed service objects are only created when the HTTP code intelligence API is used.
- Serialize only service/readiness DTOs via `model_dump(mode="json", exclude_none=True)` inside the existing `Response(status="ok", result=...)` envelope.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 3.4 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses current repository implementation and completed Epic 2 / Story 3.1 / Story 3.2 / Story 3.3 artifacts as source-of-truth context.
- Implemented `GET/POST /api/v1/code-intelligence/status` plus POST `symbols`, `definition`, `callers`, `callees`, and `impact`.
- Added strict HTTP validation for resource URI, unknown body/query fields, operation-required fields, limits, and depth; invalid input returns structured `INVALID_ARGUMENT` without echoing unsafe URI text.
- Wired operation endpoints to the shared `CodeIntelligenceService` via `CodeOperationRequest`; status uses `CodeIndexService.read_query_readiness(...)` and does not query providers.
- Preserved AST `/api/v1/code/*` behavior and added compatibility assertions for legacy invalid local-path responses.
- Verified HTTP serialization keeps user-safe service/readiness DTO fields and excludes internal/provider-native path and stdout/stderr markers.
- Completed clean BMAD code-review approval closeout with no product code changes; story and sprint tracking moved to `done`.

### File List

- `_bmad-output/implementation-artifacts/3-4-add-code-intelligence-http-api.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `openviking/server/routers/code_intelligence.py`
- `openviking/server/routers/__init__.py`
- `openviking/server/app.py`
- `openviking/service/core.py`
- `tests/server/test_api_code_intelligence.py`
- `tests/server/test_api_code.py`

### Change Log

- 2026-07-09: Created Story 3.4 with Code Intelligence HTTP API scope, AST API compatibility guardrails, service-contract wiring guidance, validation/redaction testing requirements, and status `ready-for-dev`.
- 2026-07-09: Implemented Story 3.4 Code Intelligence HTTP API, strict DTO validation, lazy service wiring, status readiness boundary, safe serialization tests, AST compatibility assertions, and moved story to `review`.
- 2026-07-09: Closed out clean BMAD code-review approval for Story 3.4 with Verdict Approve, Total Issues 0, and moved story status to `done`.

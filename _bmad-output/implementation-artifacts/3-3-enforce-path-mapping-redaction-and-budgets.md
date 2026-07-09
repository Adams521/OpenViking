---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 3.3: Enforce Path Mapping Redaction And Budgets

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 OpenViking security reviewer，
我希望 `CodeIntelligenceService` 在返回代码证据前强制执行 service-level path mapping、redaction 和输出预算，
以便 HTTP/CLI/MCP/Bot 后续消费同一服务合同时不会泄露本地路径、OV 内部 workspace、provider metadata，或返回无界源码/调用链/影响面。

## Acceptance Criteria

1. Given provider results contain `/home/...`、temp upload paths、OV data-dir workspace paths、source-checkout paths、`.codegraph` paths, or paths outside the active workspace, when service results are generated, then raw local/internal paths are absent from every user-visible/service-safe field and unmappable nodes/edges are filtered fail-closed.
2. Given provider nodes contain workspace-relative paths or absolute paths under the promoted `active/workspace`, when `CodeIntelligenceService` maps successful results, then each returned evidence node has a `viking://resources/...` URI, a normalized resource-relative path, line range, and `external_user_safe=true`; no returned node exposes `internal_path`, `workspace_path`, `index_path`, or provider-native path metadata.
3. Given provider nodes refer to generated/provider metadata such as `.codegraph/**`, `.abstract.md`, `.overview.md`, `metadata.json`, `build.lock`, or known build/cache output directories, when path mapping runs, then those nodes are omitted and counted as filtered.
4. Given a request resource URI is not strict `viking://resources/...` scope, or contains encoded slash, query, fragment, traversal, or user-scoped private resource shape, when the service receives the request, then it rejects the request before any provider call and returns/raises a sanitized validation outcome with no raw path or provider output.
5. Given a provider result returns many nodes, long snippets, call graph evidence, or impact evidence, when service results are serialized, then defaults are enforced: symbol/definition snippets max 120 lines, callers/callees call-chain nodes max 30, impact nodes/files max 50, and one serialized service result max 30,000 characters.
6. Given mapping or budget enforcement filters/truncates evidence, when the service returns a result, then `filtered_count` includes provider-reported filtered count plus service redaction/budget filtering, and any budget/truncation metadata is provider-neutral and path-safe.
7. Given Story 3.2 non-ready readiness gating or sanitized provider error behavior, when Story 3.3 changes service output, then non-ready statuses still do not call the provider, provider errors still do not mutate metadata, and full fallback productization remains Story 3.5.
8. Given Story 3.3 is service-level safety scope, when implementation is complete, then it does not create `/api/v1/code-intelligence/*` HTTP routes, stable `ov code` commands, trusted `ov codegraph` commands, MCP tools, Vikingbot tools/router changes, fallback contract productization, or changes to existing AST `/api/v1/code/outline|search|expand`.

## Tasks / Subtasks

- [x] Add service-level path mapping and budget primitives (AC: 1, 2, 3, 5, 6)
  - [x] Create `openviking/codeint/path_mapping.py` or an equivalently scoped service module for path mapping and output budget policy.
  - [x] Define strict Pydantic V2 DTOs or dataclasses for mapped evidence location and budget policy using `extra="forbid"` where serialized/test-validated.
  - [x] Map provider `internal_path` candidates by canonicalizing against `CodeIndexWorkspaceLayout.active_workspace`, validating under the active workspace, converting to resource-relative path, and joining to the request `viking://resources/...` URI.
  - [x] Filter fail-closed on absolute paths outside `active/workspace`, temp/home/source-checkout paths, parent traversal, Windows drive paths, backslash/encoded separator attacks, symlink escapes, `.codegraph/**`, generated metadata, and known build/cache output.
  - [x] Enforce default budgets in one place: `max_snippet_lines=120`, callers/callees `max_call_chain_nodes=30`, impact `max_impact_nodes=50`, and `max_result_chars=30000`.
- [x] Integrate mapping and budgets into `CodeIntelligenceService` (AC: 1, 2, 4, 5, 6, 7)
  - [x] Update successful ready-result mapping in `openviking/codeint/service.py` so external/user-safe service results contain only safe `uri`, `relative_path`, line/column range, bounded `snippet`, kind/name/qualified_name/language/score, safe counts, and safe provider-neutral metadata.
  - [x] Remove or isolate `internal_path` from the returned safe result shape; if internal DTOs remain for provider-boundary tests, ensure future upper layers cannot accidentally serialize them as user evidence.
  - [x] Validate `CodeOperationRequest.resource_uri` as strict V1 `viking://resources/...` scope before resolving workspace or calling the provider.
  - [x] Apply service filtering before building edges; remove edges whose source or target node was filtered.
  - [x] Preserve Story 3.2 behavior for non-ready statuses, provider `provider_not_found` empty OK results, sanitized provider query errors, and no metadata mutation.
  - [x] Do not read user checkout paths, temp upload paths, or raw `.codegraph` content to hydrate snippets; enforce budgets on provider-normalized snippets already returned by the provider.
- [x] Add redaction, mapping, and budget tests (AC: 1, 2, 3, 4, 5, 6, 7)
  - [x] Add focused tests under `tests/codeint/`, preferably `tests/codeint/test_path_mapping.py` plus service integration cases in `tests/codeint/test_service.py`.
  - [x] Test successful mapping for workspace-relative paths and absolute paths under `active/workspace`; assert returned URI starts with the request resource URI and raw workspace/root paths are absent.
  - [x] Test fail-closed filtering for `/home/...`, `/tmp/...`, OV data-dir raw strings, source checkout absolute paths, outside-workspace relative paths, symlink escapes, `.codegraph`, `metadata.json`, `build.lock`, `.abstract.md`, `.overview.md`, and nonexistent/unmapped provider nodes.
  - [x] Test strict resource URI rejection for non-resource scopes, `viking://user/.../resources/...`, query/fragment, encoded slash, and traversal-like segments before provider invocation.
  - [x] Test snippet truncation at 120 lines, call-chain truncation at 30 nodes, impact truncation at 50 nodes/files, serialized result character budget at 30,000 chars, and `filtered_count` accumulation.
  - [x] Keep existing Story 3.1 provider query tests and Story 3.2 service tests green.
- [x] Preserve story boundaries and records (AC: 7, 8)
  - [x] Do not add `openviking/server/routers/code_intelligence.py`.
  - [x] Do not add or modify CLI, MCP, Bot, or existing AST `/api/v1/code/*` surfaces.
  - [x] Do not implement Story 3.5 fallback suggested tools/warnings beyond preserving existing readiness/error status data.
  - [x] Update this story's Dev Agent Record, File List, Change Log, and sprint tracking only after implementation/review.
- [x] Review Follow-ups (AI)
  - [x] Reject provider-controlled node scalar fields that contain raw/encoded local paths or internal markers before they become user-visible evidence.
  - [x] Restrict provider metadata to provider-neutral safe keys and decode values before rejecting raw/encoded paths or provider-native markers.
  - [x] Cap strict resource URI length so no-node/minimal results cannot exceed the serialized result budget via top-level fields.
  - [x] Filter nodes whose provider snippet contains raw/encoded local paths or internal provider markers before snippet serialization.
  - [x] Expand provider snippet local-path detection to catch source-checkout paths under `/opt`, `/workspace`, `/workspaces`, `/root`, and `/mnt`, including encoded variants.

## Dev Notes

### Scope Boundary

- Story 3.3 owns service-level safety and bounded evidence formatting for successful ready-query results.
- In scope:
  - path mapping from provider internal/workspace path candidates to resource-relative path and `viking://resources/...` URI;
  - fail-closed redaction/filtering for unsafe or unmappable provider evidence;
  - snippet, call-chain, impact, and serialized character budgets;
  - strict service-level resource URI boundary;
  - tests proving no local/internal paths survive in service-safe result payloads.
- Out of scope:
  - HTTP `/api/v1/code-intelligence/*` routes and request/response models (Story 3.4);
  - full fallback contract, suggested fallback tools, user warning text, warning logs, telemetry fields, or metadata mutation on query failure (Story 3.5 / Epic 5);
  - stable CLI, trusted native CLI, MCP tools, Vikingbot tools/router, Bot `qa_readonly` allowlist changes (Epic 4);
  - Codegraph-backed `references` or `outline`;
  - query-time indexing, rebuild, waiting, stale evidence, or lifecycle mutation.

### Current Code State

- `openviking/codeint/service.py` currently implements strict internal service DTOs and `CodeIntelligenceService`.
  - `CodeOperationRequest` accepts `operation`, `resource_uri`, `account_id`, query/symbol/kind/limit/depth, and `include_snippets`.
  - `CodeOperationLocation` currently carries `internal_path`, `path_scope="workspace_relative"`, and `external_user_safe=False`; this was intentional for Story 3.2 but must not remain the final safe evidence shape after Story 3.3.
  - `CodeIntelligenceService.query(...)` resolves `layout.active_workspace`, checks `read_query_readiness(...)`, calls exactly one provider method for ready indexes, and maps provider DTOs without final path mapping or budget enforcement.
  - `_not_ready_result(...)` returns `readiness` and never calls the provider; preserve this.
  - Provider errors are sanitized with `sanitize_code_index_last_error(...)` and do not update index metadata; preserve this until Story 3.5 explicitly changes query-failure persistence.
- `openviking/codeint/providers/base.py` defines provider query DTOs.
  - `ProviderCodeLocation.internal_path` is explicitly an internal path candidate, not external evidence.
  - Provider DTOs intentionally have no `uri` field and no product response contract.
- `openviking/codeint/providers/codegraph.py` already normalizes Codegraph paths to workspace-relative candidates and rejects many outside-workspace paths.
  - Do not trust this as the only safety layer; Story 3.3 service-level mapper must revalidate because upper service contracts must be provider-neutral and fail-closed for any future provider.
  - Do not move Codegraph-native command parsing out of this file.
- `openviking/codeint/index_service.py` is the workspace/readiness authority.
  - Use `CodeIndexService.resolve_workspace(...)` and `read_query_readiness(...)` as the Story 3.2 gate.
  - `CodeIndexWorkspaceLayout.active_workspace` is the only accepted query workspace for mapping.
- `openviking/codeint/snapshot.py` defines source snapshot filtering primitives and constants.
  - Snapshot materialization filters `.codegraph`, generated OV docs/metadata, and build/cache directories before indexing.
  - Reuse or expose these filtering rules rather than inventing divergent allow/deny lists in the mapper.
- `openviking/utils/path_safety.py` has `sanitize_relative_viking_path(...)` and `safe_join_viking_uri(...)`.
  - These helpers reject absolute paths, Windows drive prefixes, and parent traversal; they normalize backslashes to forward slashes.
  - They do not by themselves validate strict `viking://resources/...` scope or encoded slash/query/fragment; add service-level validation where needed.
- Current tests:
  - `tests/codeint/test_service.py` proves Story 3.2 readiness gating, provider call count, not-found empty OK behavior, sanitized provider errors, and DTO strictness.
  - `tests/codeint/test_provider_codegraph_queries.py` proves provider parsing, staging workspace rejection, provider not-found normalization, and provider-level path sanitization.
  - `tests/codeint/test_snapshot_builder.py` proves snapshot filtering and unsafe source path rejection.
  - `tests/unit/test_path_safety.py` proves generic relative Viking path safety helpers.

### Files To Create Or Update

- Likely create:
  - `openviking/codeint/path_mapping.py`
  - `tests/codeint/test_path_mapping.py`
- Likely update:
  - `openviking/codeint/service.py`
  - `openviking/codeint/__init__.py` if new public internal DTOs/helpers need intentional exports
  - `tests/codeint/test_service.py`
- Update only if implementation evidence requires it:
  - `openviking/codeint/snapshot.py` to expose reusable path filtering helper(s) from existing constants.
  - `openviking/codeint/models.py` only for shared strict DTOs that clearly belong with status/config models.
- Do not modify for Story 3.3:
  - `openviking/server/routers/code_intelligence.py`
  - existing `/api/v1/code/outline|search|expand` router/tests except running compatibility tests if accidentally touched
  - `openviking/codeint/providers/codegraph.py` unless a provider regression is discovered and fixed with provider tests
  - `openviking/codeint/lifecycle.py`
  - `openviking/service/resource_service.py`
  - Bot/MCP code under `bot/`
  - Rust CLI surfaces under `crates/`

### Implementation Guardrails

- Treat all provider nodes as untrusted even when they came from `CodegraphProvider`.
- Path mapping flow must be:

```text
provider internal path candidate
  -> canonical active-workspace-contained path
  -> resource-relative path
  -> viking://resources/<resource>/<relative-path>
```

- If any mapping step fails, omit the node. Never return the rejected raw path in node data, warnings, errors, provider metadata, debug metadata, or test-visible safe payloads.
- For absolute paths under `active/workspace`, map to resource-relative path and never echo the absolute path.
- For workspace-relative paths, join to `active_workspace`, resolve/canonicalize, verify the resolved path stays under `active_workspace`, then convert to POSIX relative path.
- If a path exists and resolves through a symlink outside `active_workspace`, filter it.
- If a path does not exist, only map it if the relative path is still safe and known to come from the active snapshot contract; otherwise filter and count it. Tests should include an explicit unmapped/nonexistent case to lock the chosen behavior.
- Do not include provider raw JSON, command tuples, stdout/stderr, raw provider metadata, workspace paths, index paths, or local source paths in service-safe result DTOs.
- Budget enforcement should run after redaction/mapping so char budget cannot preserve unsafe strings from filtered nodes.
- Keep `filtered_count` deterministic: start with provider `filtered_count or 0`, add service path-redaction filters, add budget truncation filters.
- Keep edge filtering deterministic: if either endpoint node is absent after mapping/budget filtering, omit the edge.
- Character budget should be tested against deterministic serialization, e.g. `json.dumps(result.model_dump(mode="json", exclude_none=True), ensure_ascii=False)`.
- Avoid new dependencies. Use stdlib, existing Pydantic V2 patterns, `Path`, and existing OpenViking URI/path helpers.

### Previous Story Intelligence

- Story 2.1 established strict Pydantic V2 model style, provider-neutral config/status models, and allowlist-based external status redaction.
- Story 2.2 established Codegraph provider probe/build isolation, supported Codegraph `1.2.0`, schema/extraction version `24`, command capability probing, and sanitized provider errors.
- Story 2.3 established OV-managed workspace/materialization/metadata primitives and ready metadata validation for `active/workspace/.codegraph`.
- Story 2.4 established add-resource lifecycle semantics and moved provider build off the event loop for wait=false background behavior. Story 3.3 must not touch add-resource.
- Story 2.5 centralized sanitized terminal status/warnings and safe admin warning logs. Do not reintroduce raw path/log leaks in query results.
- Story 2.6 added wait/stale semantics and `CodeIndexService.read_query_readiness(...)`; Story 3.3 must preserve non-ready no-provider-call behavior.
- Story 3.1 added provider stable query DTOs and Codegraph fixture parsing; service path mapping should consume provider DTOs and not parse Codegraph JSON.
- Story 3.2 added internal `CodeIntelligenceService`; Story 3.3 builds directly on this service and changes its successful evidence output to be user-safe and bounded.
- Current worktree contains many uncommitted Epic 2 and Story 3.1/3.2 files. Treat current files as source of truth and do not revert unrelated modifications.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- The actionable source of truth for Story 3.3 is the current working tree plus completed Epic 2 / Story 3.1 / Story 3.2 artifacts, not older committed history.
- Recent implementation patterns emphasize strict readonly/resource boundaries, path redaction, lock/readiness correctness, event-loop non-blocking behavior, and targeted regression tests.

### Latest Technical Information

- No new package, SDK, framework, or external API is required for Story 3.3.
- No web documentation lookup is required because implementation should use repo-local service/provider DTOs, stdlib path handling, existing Pydantic V2 model patterns, and current local Codegraph adapter behavior.
- Normal CI for Story 3.3 must remain fake-provider/fixture based and must not require a real Codegraph binary.

### Testing Requirements

Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py
uv run ruff check openviking/codeint tests/codeint
git diff --check
```

If service DTOs/path mapper typing is non-trivial, also run:

```bash
uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/path_mapping.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py
```

If any HTTP route, CLI, MCP, Bot, or `ResourceService.add_resource(...)` behavior is touched unexpectedly, stop and re-scope before continuing; those surfaces are not Story 3.3.

Useful broader regression when time allows:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py
```

Known broader-suite caveats from Story 3.2:

- Full `uv run pytest -q -p no:cacheprovider -o addopts=''` was blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`.
- Broader `tests` excluding `tests/oc2ov_test` was blocked by unrelated missing optional dependencies `psutil` and `google.genai`.

### Project Structure Notes

- Keep provider adapter concerns under `openviking/codeint/providers/`.
- Keep service safety/mapping/budget code under `openviking/codeint/`.
- Keep focused unit tests under `tests/codeint/`.
- Do not add product docs, server router modules, CLI command modules, MCP schemas, or Bot tools for Story 3.3.
- No `project-context.md` persistent facts were present in the repository during story creation.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 3.3]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/architecture.md#Proposed Modules]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Constraints]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Path Mapping]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Budgets]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/architecture-decisions.md#Path Mapping]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Security Contract]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Redaction test matrix]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: docs/agent-memory/log/2026-07-08-provider-stable-query-protocol.md]
- [Source: docs/agent-memory/log/2026-07-08-code-index-wait-stale-semantics.md]
- [Source: _bmad-output/implementation-artifacts/3-1-expand-provider-protocol-for-stable-queries.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-2-implement-stable-code-operations.md#Dev Notes]
- [Source: openviking/codeint/service.py]
- [Source: openviking/codeint/providers/base.py]
- [Source: openviking/codeint/providers/codegraph.py]
- [Source: openviking/codeint/index_service.py#CodeIndexService.read_query_readiness]
- [Source: openviking/codeint/snapshot.py]
- [Source: openviking/utils/path_safety.py]
- [Source: tests/codeint/test_service.py]
- [Source: tests/codeint/test_provider_codegraph_queries.py]
- [Source: tests/codeint/test_snapshot_builder.py]
- [Source: tests/unit/test_path_safety.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Implementation Plan

- Second review follow-up: add a focused RED test proving unsafe encoded/local/internal marker content in provider snippets is not serialized, then enforce snippet safety in `CodeIntelligenceService` before truncation and DTO construction so affected nodes and dependent edges are filtered fail-closed.
- Third review follow-up: add a focused RED test proving broader source-checkout/local absolute paths under `/opt`, `/workspace`, `/workspaces`, `/root`, and `/mnt` are rejected from provider snippets, then extend service-level snippet unsafe-text detection to match the existing codeint sensitive path policy roots after repeated decoding.

### Debug Log References

- RED: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py` failed during collection before implementation with missing `openviking.codeint.path_mapping`.
- GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py` passed: 116 tests.
- Broader codeint regression: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` passed: 105 tests.
- Static checks: `uv run ruff check openviking/codeint tests/codeint` passed; `uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/path_mapping.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` passed; `git diff --check` passed.
- Full regression attempt: `uv run pytest -q -p no:cacheprovider -o addopts=''` blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`; rerun excluding `tests/oc2ov_test` blocked by missing optional dependencies `psutil` and `google.genai`.
- REVIEW RED: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py` failed with 5 expected regressions covering long resource URI acceptance, unsafe node `name`/`qualified_name`/`kind`, unsafe edge `relationship`, and raw/encoded provider metadata leakage.
- REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py` passed: 68 tests.
- REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py` passed: 121 tests.
- REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` passed: 105 tests.
- REVIEW STATIC: `uv run ruff check openviking/codeint tests/codeint` passed; `uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/path_mapping.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` passed; `git diff --check` passed.
- SECOND REVIEW RED: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py -k unsafe_provider_snippets` failed as expected because unsafe encoded/local/internal marker snippets were serialized as nodes.
- SECOND REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py -k unsafe_provider_snippets` passed: 1 test.
- SECOND REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py` passed: 69 tests.
- SECOND REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py` passed: 122 tests.
- SECOND REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` passed: 105 tests.
- SECOND REVIEW STATIC: `uv run ruff check openviking/codeint tests/codeint` passed; `uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/path_mapping.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` passed; `git diff --check` passed.
- SECOND REVIEW FULL REGRESSION ATTEMPT: `uv run pytest -q -p no:cacheprovider -o addopts=''` blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`; rerun excluding `tests/oc2ov_test` blocked by unrelated missing optional dependencies `psutil` and `google.genai`.
- THIRD REVIEW RED: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py -k source_checkout_absolute_paths` failed as expected because `/opt` and encoded `/workspace` provider snippet paths were serialized as nodes.
- THIRD REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_service.py -k source_checkout_absolute_paths` passed: 1 test.
- THIRD REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py` passed: 70 tests.
- THIRD REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_path_mapping.py tests/codeint/test_service.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_models.py` passed: 123 tests.
- THIRD REVIEW GREEN: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_provider_codegraph_queries.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` passed: 105 tests.
- THIRD REVIEW STATIC: `uv run ruff check openviking/codeint tests/codeint` passed; `uv run mypy --follow-imports=skip openviking/codeint/service.py openviking/codeint/path_mapping.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` passed; `git diff --check` passed.
- THIRD REVIEW FULL REGRESSION ATTEMPT: `uv run pytest -q -p no:cacheprovider -o addopts=''` blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`; rerun excluding `tests/oc2ov_test` blocked by unrelated missing optional dependencies `psutil` and `google.genai`.
- FOURTH REVIEW APPROVE: BMAD code-review closeout recorded clean approval with Verdict `Approve`, Total Issues `0`, targeted pytest 123 passed, ruff passed, mypy passed, and `git diff --check` passed.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 3.3 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses current repository implementation and completed Epic 2 / Story 3.1 / Story 3.2 artifacts as source-of-truth context.
- Implemented strict service-level `viking://resources/...` request validation before workspace resolution/provider calls, with sanitized `ValueError` outcomes.
- Added fail-closed provider path mapping to resource-relative safe locations and `viking://resources/...` evidence URIs; unsafe/unmapped/generated/provider paths are filtered before edge construction.
- Replaced returned service evidence locations with safe URI/relative path/line range DTOs and removed serializable `internal_path` exposure from `CodeOperationResult` nodes.
- Enforced snippet, call-chain, impact, and serialized-result budgets with provider-neutral truncation metadata and accumulated `filtered_count`.
- Preserved Story 3.2 readiness gating, provider-not-found empty OK behavior, sanitized provider query errors, and metadata immutability.
- Review follow-up: added service-level validation for provider-controlled node/edge scalars so raw/encoded local paths or internal markers are filtered fail-closed before serialization.
- Review follow-up: replaced permissive provider metadata sanitization with provider-neutral key allowlist plus repeated percent-decoding of string values before rejecting unsafe path/provider markers.
- Review follow-up: capped strict resource URI length to prevent oversized minimal/no-node service results from bypassing the serialized result budget through top-level fields.
- Second review follow-up: added fail-closed snippet safety validation before snippet truncation/serialization so nodes containing raw/encoded local paths or internal provider markers are filtered and dependent edges are removed.
- Third review follow-up: expanded provider snippet local absolute/source-checkout path detection so nodes containing `/opt`, `/workspace`, `/workspaces`, `/root`, or `/mnt` paths, including repeated-encoded variants, are filtered and dependent edges are removed.
- Fourth-round BMAD code-review closeout: clean approval recorded with Verdict `Approve`, Total Issues `0`, and Story 3.3 moved to `done`.

### File List

- `_bmad-output/implementation-artifacts/3-3-enforce-path-mapping-redaction-and-budgets.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `openviking/codeint/__init__.py`
- `openviking/codeint/path_mapping.py`
- `openviking/codeint/service.py`
- `tests/codeint/test_path_mapping.py`
- `tests/codeint/test_service.py`

### Change Log

- 2026-07-09: Created Story 3.3 with service-level path mapping, redaction, and output budget scope; status `ready-for-dev`.
- 2026-07-09: Implemented Story 3.3 service-level path mapping, redaction, budgets, strict resource URI validation, and focused regression coverage; status `review`.
- 2026-07-09: Addressed Story 3.3 review follow-up findings for provider scalar redaction, metadata allowlisting/decoding, and no-node result budget protection; status `review`.
- 2026-07-09: Addressed second Story 3.3 review follow-up for unsafe provider snippet redaction/filtering; status `review`.
- 2026-07-09: Addressed third Story 3.3 review follow-up for broader provider snippet source-checkout/local absolute path filtering; status `review`.
- 2026-07-09: Closed out clean fourth-round BMAD code review approval with Verdict `Approve` and Total Issues `0`; status `done`.

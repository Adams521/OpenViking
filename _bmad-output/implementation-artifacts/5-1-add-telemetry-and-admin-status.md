---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 5.1: Add Telemetry And Admin Status

Status: review

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 OpenViking 管理员，
我希望 Code Intelligence 的 index status、build terminal events 和 query fallback events 在 telemetry、warning logs 和 admin status 中可见，
以便诊断 Codegraph provider、index lifecycle 与 query fallback 故障，同时不会接触内部 workspace path、provider raw output 或敏感资源路径。

## Acceptance Criteria

1. Given code index build reaches terminal `failed` or `incompatible`, when warning logs and telemetry are inspected, then they include safe diagnostic context: `resource_uri`, `account_id` when available, `provider`, `provider_version` and `schema_version` when known, terminal `status`, sanitized `error_code`, sanitized `error_summary`, `request_id` or `telemetry_id`, and `duration_ms` when available.
2. Given code intelligence query falls back because index readiness is `missing`, `building`, `stale`, `failed`, or `incompatible`, when logs and telemetry are inspected, then they include `event`, `operation`, `resource_uri`, `provider`, provider version/schema when known, `index_status`, `fallback.mode`, `fallback.reason`, sanitized last error fields when present, and request/telemetry correlation ID.
3. Given provider query failure occurs against a previously `ready` index, when the operation returns handled fallback with reason `provider_query_failed`, then the same safe query fallback event is logged and counted; when provider returns `provider_not_found`, then existing OK-empty behavior is preserved and no fallback event is counted.
4. Given an administrator inspects code intelligence operational status, when the admin/status surface is called for a resource, then it returns a safe allowlisted status derived from existing `CodeIndexService.read_query_readiness(...)` and persisted metadata, including current index status, provider, provider version/schema/capabilities when known, warnings/fallback metadata, sanitized last error, and correlation-friendly fields.
5. Given admin/status payloads, logs, telemetry summaries, and user-visible fallback responses are serialized, then they must not expose `workspace_path`, `index_path`, `source_fingerprint`, `resource_revision`, local absolute paths, OV data-dir paths, temp upload paths, `.codegraph`, `active/workspace`, `build.lock`, `metadata.json`, raw stdout/stderr, provider-native JSON, stack traces, or credential-like strings.
6. Given telemetry summaries are generated, when Code Intelligence build or query fallback events have occurred, then a low-cardinality `code_intelligence` section or equivalent counters are available for operational visibility, grouped only by bounded fields such as event/status/reason/operation/provider; resource URI and symbol/query text must not become metric labels.
7. Given existing Story 2.5 build warning behavior is present, when Story 5.1 extends observability, then existing structured log field names and tests remain backward compatible and are extended through a shared observability path rather than duplicated ad hoc logging.
8. Given Story 5.1 owns operational visibility only, when implementation is complete, then it must not add query-time build, rebuild, reindex, stale refresh, watcher behavior, provider compatibility probing policy, or lifecycle state transitions beyond reading and reporting existing status.
9. Given Epic 4 surfaces are complete, when Story 5.1 implementation is complete, then stable `ov code`, trusted native `ov codegraph`, MCP code tools, and Vikingbot code tools/router keep their existing behavior; do not add new CLI/MCP/Bot features, commands, tool names, or routing capabilities for this story.
10. Given Codegraph-backed `references` and `outline` remain deferred, when Story 5.1 implementation is complete, then it must not add `references`, `outline`, expanded stable operation names, or provider-native output parsing above the adapter boundary.
11. Given focused validation runs, when implementation is ready for review, then tests cover build terminal logging/telemetry, query fallback logging/telemetry, admin/status safe serialization and authorization, redaction poison cases, provider-not-found non-fallback behavior, and no provider calls for non-ready statuses.
12. Given final verification runs, when `git diff --check`, focused pytest, and focused lint/type checks are complete, then results are recorded in this story's Dev Agent Record with any unrelated broader-suite blockers clearly separated.

## Tasks / Subtasks

- [x] Lock current behavior with focused tests before product edits (AC: 1, 2, 3, 5, 7, 11)
  - [x] Extend `tests/service/test_resource_service_codeint.py` to assert existing build terminal warning log fields remain present and sanitized for `failed` and `incompatible`.
  - [x] Add or extend `tests/codeint/test_service.py` coverage for non-ready query fallback observability across `missing`, `building`, `stale`, `failed`, and `incompatible`, proving no provider call, no wait, no build, no rebuild, and no metadata mutation.
  - [x] Add provider query failure tests proving `provider_query_failed` emits safe observability while `provider_not_found` remains `status=ok` with empty evidence and no fallback count.
  - [x] Add redaction poison assertions for event payloads and serialized summaries using forbidden markers such as `/home/`, `/tmp/openviking-upload`, `/var/lib/openviking`, `.codegraph`, `active/workspace`, `metadata.json`, `build.lock`, `stdout`, `stderr`, `Traceback`, and provider-native JSON fragments.
- [x] Add a narrow Code Intelligence observability helper (AC: 1, 2, 3, 5, 6, 7)
  - [x] Create `openviking/codeint/observability.py` or an equivalent narrow module to build safe event payloads from `ExternalCodeIndexStatus`, `CodeOperationResult`, fallback metadata, and sanitized last errors.
  - [x] Use allowlisted fields only; never copy internal metadata dictionaries, raw provider result payloads, local file paths, raw exception strings, stdout/stderr, command tuples, or stack traces into logs or telemetry.
  - [x] Record events through existing `openviking.telemetry.context.get_current_telemetry()` patterns and keep telemetry disabled/no-op safe when no telemetry context exists.
  - [x] Use bounded counter names or tags for status/reason/operation/provider; keep `resource_uri`, symbol names, query strings, file paths, snippets, and error summaries out of metric labels.
  - [x] Preserve request/telemetry correlation by including existing `telemetry_id` and request ID where available rather than introducing a new tracing system.
- [x] Extend build terminal observability without changing lifecycle semantics (AC: 1, 5, 7, 8)
  - [x] Update `ResourceService._log_code_index_terminal_failure(...)` or its direct helper path to call the shared observability helper while preserving the current `event=code_index_build_failed` warning log contract.
  - [x] Keep background `code_intelligence.wait=false` behavior unchanged: immediate response remains successful with `status=building`, terminal failure is persisted/logged later, and resource import is not failed by code indexing.
  - [x] Do not change `CodeIndexBuildLifecycle`, snapshot materialization, promotion, lock semantics, stale marking, or rebuild decisions except for reading already-sanitized terminal status for observability.
- [x] Instrument query fallback observability in the stable service boundary (AC: 2, 3, 5, 8, 10)
  - [x] Update `CodeIntelligenceService._not_ready_result(...)` or an equivalent single query fallback path to emit safe observability for non-ready fallback results.
  - [x] Update provider-query-failure fallback handling to emit `provider_query_failed` observability after provider errors are sanitized and before returning handled fallback.
  - [x] Keep `provider_not_found` as OK empty result and do not count it as fallback.
  - [x] Preserve existing V1 fallback DTOs, warnings, budgets, path mapping, provider metadata filtering, and HTTP envelope behavior from Stories 3.2-3.5.
  - [x] Do not add query-time indexing, waiting, rebuild, stale refresh, `references`, `outline`, or provider-native output parsing.
- [x] Add a minimal admin/status visibility surface (AC: 4, 5, 8, 9, 10, 11)
  - [x] Prefer reusing the existing `/api/v1/code-intelligence/status` safe DTO for user/resource status; if administrator-only visibility needs a separate endpoint, add only a narrow read-only route such as an admin router status lookup that delegates to `CodeIndexService.read_query_readiness(...)`.
  - [x] Protect any new admin endpoint with the repository's existing admin/root authorization pattern; do not create an unauthenticated status listing.
  - [x] Keep the response resource-scoped and bounded. Do not recursively scan all code index workspaces, expose local workspace/index paths, or introduce a dashboard/UI.
  - [x] Do not modify stable `ov code`, trusted native `ov codegraph`, MCP tools, Vikingbot tools/router, or Bot allowlists for this story.
- [x] Add telemetry summary support for operational visibility (AC: 2, 3, 6, 11)
  - [x] Extend existing telemetry summary builder/runtime code with a Code Intelligence section or equivalent counters for build terminal events and query fallback events.
  - [x] Keep fields low-cardinality and sanitized; summaries may include counts by event/status/reason/operation/provider but must not include resource URI, local paths, symbol names, snippets, or raw error summaries as labels.
  - [x] Add tests for enabled telemetry context and disabled/no-op telemetry context.
- [x] Execute focused validation and update story records (AC: 11, 12)
  - [x] Run focused tests for code intelligence service, resource-service lifecycle observability, admin/status API, telemetry summary, and redaction.
  - [x] Run focused lint/type checks for touched modules and tests.
  - [x] Run `git diff --check`.
  - [x] Update this story's Dev Agent Record, File List, Change Log, and sprint tracking after implementation/review.
- [x] Review Follow-ups (AI)
  - [x] [AI-Review][HIGH] Harden provider/version/schema/capability redaction for credential-like, uppercase, and repeatedly URL-encoded markers across admin status, build logs, and query fallback observability.

## Dev Notes

### Scope Boundary

- Story 5.1 is limited to telemetry/admin status for Code Intelligence operational visibility.
- In scope:
  - safe structured warning logs for build terminal failures;
  - telemetry counters/summary for build terminal and query fallback events;
  - query fallback event observability for non-ready readiness and provider query failures;
  - resource-scoped admin/status visibility using existing sanitized status metadata;
  - redaction and authorization tests for operational payloads.
- Out of scope:
  - Story 5.2 reindex/stale lifecycle, stale refresh, rebuild/reindex endpoints, file watchers, query-time build, or lifecycle state-machine changes;
  - Story 5.3 provider compatibility regression suite, provider upgrade policy, or broad compatibility matrix;
  - stable `ov code` CLI, trusted native `ov codegraph` CLI, MCP code tools, Vikingbot code tools/router, Bot `qa_readonly` allowlist, or any new CLI/MCP/Bot feature;
  - Codegraph-backed `references`, `outline`, or new stable operation names;
  - Studio dashboard/UI, broad resource inventory scanning, or exposing internal workspace/index paths.

### Current Code State From Epic 2 Lifecycle

- `openviking/codeint/models.py` defines `CodeIndexStatus` values `missing`, `building`, `ready`, `stale`, `failed`, and `incompatible`; internal metadata includes service-only fields such as `workspace_path`, `index_path`, `source_fingerprint`, and `resource_revision`.
- `ExternalCodeIndexStatus` and status sanitizers already provide the safe allowlist boundary for external status. Story 5.1 should reuse this boundary instead of serializing internal metadata.
- `openviking/codeint/index_service.py` owns metadata read/write, readiness mapping, terminal metadata recording, stale marking, and ready promotion validation. `read_query_readiness(...)` is the read-only source of truth for query/admin status.
- `openviking/codeint/lifecycle.py` writes `building`, runs provider build via `asyncio.to_thread(...)`, promotes ready builds, and records failed/incompatible terminal metadata. Story 5.1 should observe lifecycle outcomes, not change lifecycle transitions.
- `openviking/service/resource_service.py` already calls code index lifecycle after successful resource import and logs terminal build failures through `_log_code_index_terminal_failure(...)`.
- Current build failure logs include `event=code_index_build_failed`, `resource_uri`, `account_id`, provider/version/schema fields, status, sanitized error code/summary, telemetry ID, and duration. Story 5.1 should preserve and centralize this contract while adding telemetry/admin visibility.

### Current Code State From Epic 3 Service/API/Fallback

- `openviking/codeint/service.py::CodeIntelligenceService.query(...)` validates strict `viking://resources/...` URIs, resolves OV-managed workspace, reads readiness, and calls provider query methods only when readiness is `ready`.
- Non-ready readiness returns handled fallback through `_not_ready_result(...)` with empty evidence, stable fallback reasons, safe warnings, and no provider calls or metadata mutation.
- Provider query failures return handled fallback with reason `provider_query_failed`; `provider_not_found` remains OK empty result.
- `openviking/server/routers/code_intelligence.py` exposes stable `/api/v1/code-intelligence/status|symbols|definition|callers|callees|impact` and serializes DTOs with safe JSON-compatible dumps.
- Existing fallback and redaction behavior from Story 3.5 must remain stable; Story 5.1 adds observability around those outcomes instead of changing the result contract.

### Current Code State From Epic 4 Surfaces

- Story 4.1 completed stable `ov code status|symbols|definition|callers|callees|impact` CLI on top of stable HTTP contract.
- Story 4.2 completed trusted-local native `ov codegraph workspace|exec`, which is the only surface allowed to expose native workspace/provider output for local diagnostics.
- Story 4.3 completed MCP readonly code tools with strict resource URI validation, handled fallback output, and redaction.
- Story 4.4 completed Vikingbot readonly code tools and `QueryRouter` for `qa_readonly`.
- Story 5.1 must not expand or modify those CLI/MCP/Bot surfaces; they should automatically benefit only from existing stable status/fallback DTOs if service-side observability changes are invisible to their contracts.

### Admin Status Guidance

- The existing Code Intelligence status endpoint already returns a safe resource-scoped `ExternalCodeIndexStatus`. Reuse it where it satisfies operator needs.
- If a distinct administrator endpoint is necessary, keep it narrow and read-only:
  - delegate to `CodeIndexService.read_query_readiness(...)`;
  - require existing admin/root authorization;
  - accept explicit `resource_uri` and account context rather than scanning all workspaces;
  - return safe DTO fields only;
  - avoid dashboard/UI work.
- Do not expose internal paths, source fingerprints, resource revisions, build IDs if they reveal internal layout, raw provider metadata, or local filesystem details.

### Observability Guidance

- Prefer one shared helper to construct observability payloads for both build terminal and query fallback events.
- Log/telemetry event payloads may include diagnostic values that are safe and bounded:
  - event name, resource URI, account ID when available, provider, version/schema, status, fallback mode/reason, operation, sanitized error code, sanitized error summary, request ID, telemetry ID, and duration.
- Metric labels or summary grouping must stay low-cardinality:
  - allowed as labels/groups: event, status, reason, operation, provider;
  - not allowed as labels/groups: resource URI, account ID, user ID, symbol, query, file path, snippet, full error text, local path, workspace path.
- Keep telemetry disabled path cheap and no-op safe.

### Safety And Redaction Guardrails

- Treat all provider output, provider metadata, exception text, persisted terminal metadata, and response DTO fields as untrusted until sanitized.
- Forbidden in admin/status/log/telemetry/user-visible payloads:
  - `/home/`, `/tmp/openviking-upload`, `/var/lib/openviking`, Windows absolute paths, source checkout paths, OV data-dir paths;
  - `.codegraph`, `active/workspace`, `builds/`, `metadata.json`, `build.lock`;
  - `workspace_path`, `index_path`, `source_fingerprint`, `resource_revision`;
  - raw stdout/stderr labels, provider-native JSON blobs, stack traces, `Traceback`, commands, credentials, tokens, and secrets.
- Use stable generic warning text for users and sanitized short summaries for administrators.

### Current Files Likely To Update During Implementation

- Likely update:
  - `openviking/codeint/observability.py` or equivalent new narrow helper;
  - `openviking/codeint/service.py`;
  - `openviking/service/resource_service.py`;
  - `openviking/telemetry/operation.py` or the existing telemetry summary builder/runtime modules;
  - `openviking/server/routers/code_intelligence.py` only if existing status response needs a small safe field addition;
  - `openviking/server/routers/admin.py` only if a distinct admin-only status endpoint is required.
- Likely tests:
  - `tests/service/test_resource_service_codeint.py`;
  - `tests/codeint/test_service.py`;
  - `tests/server/test_api_code_intelligence.py`;
  - `tests/server/test_admin_api.py` or a new focused admin status test module;
  - telemetry tests under the existing `tests/telemetry` or server telemetry test area if present.
- Avoid modifying:
  - `openviking/codeint/lifecycle.py`, `snapshot.py`, or provider build state transitions unless an observability-only read hook is unavoidable;
  - provider-native command parsing in `openviking/codeint/providers/codegraph.py`;
  - CLI, MCP, Bot, stable tool schemas, or resource ingestion contracts.

### Previous Story Intelligence

- Story 2.5 established build failure isolation and structured admin warning logs. It deliberately did not add broad telemetry/admin status endpoints.
- Story 2.6 established wait/stale semantics. Story 5.1 must not change those semantics; stale remains a status/fallback signal only until Story 5.2.
- Story 3.1 kept provider-native execution and JSON parsing inside the Codegraph adapter.
- Story 3.2 established the stable service boundary and no-provider-call behavior for non-ready indexes.
- Story 3.3 established path mapping, evidence redaction, snippet/result budgets, and safe provider metadata filtering.
- Story 3.4 exposed stable HTTP Code Intelligence endpoints.
- Story 3.5 finalized handled fallback contract and explicitly deferred telemetry/admin status to Epic 5.
- Story 4.1, 4.2, 4.3, and 4.4 completed stable CLI, trusted native CLI, MCP, and Bot surfaces. Story 5.1 should not revisit those surfaces.

### Git Intelligence Summary

- Last observed commit baseline: `4af406d3811b797854febcfefc3b105906de6b9a` (`feat: harden bot readonly resource access`).
- The current worktree contains many uncommitted BMAD and product changes from prior epics. Treat current files as the source of truth and do not revert, reset, or checkout unrelated files.
- Story creation for 5.1 updates only this story artifact and sprint tracking.

### Latest Technical Information

- No new package, SDK, framework, external service, or dependency is required for Story 5.1.
- The story relies on repository-local contracts already present in the current worktree:
  - Pydantic V2 DTOs and `model_dump(mode="json", exclude_none=True)` patterns;
  - existing FastAPI/router authorization patterns;
  - existing `openviking.telemetry` runtime/context patterns;
  - existing Code Intelligence status/fallback DTOs and sanitizers.
- External documentation research is not required because this story is a repo-local observability/admin-status story, not a dependency or external API upgrade.

### Testing Requirements

Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/service/test_resource_service_codeint.py tests/codeint/test_service.py tests/server/test_api_code_intelligence.py tests/server/test_admin_api.py
uv run ruff check openviking/codeint openviking/service/resource_service.py openviking/server/routers/code_intelligence.py openviking/server/routers/admin.py openviking/telemetry tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_code_intelligence.py tests/server/test_admin_api.py
git diff --check
```

If the implementation adds a new admin status test module instead of updating `tests/server/test_admin_api.py`, replace that test path in the commands above.

If telemetry summary changes touch type-sensitive DTOs or request models, also run:

```bash
uv run mypy --follow-imports=skip openviking/codeint openviking/service/resource_service.py openviking/server/routers/code_intelligence.py openviking/server/routers/admin.py openviking/telemetry
```

Known broader-suite caveat from earlier stories:

- Full-suite pytest collection has previously been blocked by unrelated optional test/dependency issues. If that remains true, report focused validation and the unrelated broader-suite blocker separately.

### Project Structure Notes

- Keep Code Intelligence observability under `openviking/codeint/` and existing telemetry modules.
- Keep resource import build-terminal integration in `openviking/service/resource_service.py`.
- Keep status/admin routing in existing server router structure.
- Keep tests focused under `tests/codeint/`, `tests/service/`, `tests/server/`, and telemetry test locations already used by the repository.
- No `project-context.md` persistent facts were present during story creation.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 5.1]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Index Workspace]
- [Source: _bmad-output/planning-artifacts/architecture.md#State Machine]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Constraints]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Failure Behavior]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Endpoint Namespace]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Query Interaction]
- [Source: _bmad-output/specs/spec-codegraph-integration/provider-adapter.md#Provider Boundary]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Redaction Tests]
- [Source: _bmad-output/specs/spec-codegraph-integration/cli-contract.md#Stable CLI]
- [Source: _bmad-output/specs/spec-codegraph-integration/bot-routing.md#Fallback behavior]
- [Source: _bmad-output/implementation-artifacts/2-5-isolate-build-failures-and-warnings.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-6-implement-wait-and-stale-semantics.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-1-expand-provider-protocol-for-stable-queries.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-2-implement-stable-code-operations.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-3-enforce-path-mapping-redaction-and-budgets.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-4-add-code-intelligence-http-api.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-5-implement-fallback-contract.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/4-1-add-stable-ov-code-cli.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/4-2-add-trusted-ov-codegraph-native-cli.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/4-3-add-mcp-readonly-code-tools.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/4-4-add-vikingbot-code-tools-and-router.md#Dev Notes]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/index_service.py]
- [Source: openviking/codeint/lifecycle.py]
- [Source: openviking/codeint/service.py]
- [Source: openviking/codeint/providers/base.py]
- [Source: openviking/codeint/providers/codegraph.py]
- [Source: openviking/service/resource_service.py]
- [Source: openviking/server/routers/code_intelligence.py]
- [Source: openviking/server/routers/admin.py]
- [Source: openviking/server/routers/console.py]
- [Source: openviking/telemetry/context.py]
- [Source: openviking/telemetry/operation.py]
- [Source: openviking/server/telemetry.py]
- [Source: tests/service/test_resource_service_codeint.py]
- [Source: tests/codeint/test_service.py]
- [Source: tests/server/test_api_code_intelligence.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- 2026-07-09: 由 `bmad-create-story` 创建；story 创建阶段未修改产品代码。
- 2026-07-09: 已读取 `sprint-status.yaml` 并确认首个 backlog story 为 `5-1-add-telemetry-and-admin-status`。
- 2026-07-09: 已读取 planning artifacts、specs、前序 Epic 2/3/4 story artifacts、当前 Code Intelligence lifecycle/service/API/fallback/CLI/MCP/Bot 相关代码上下文。
- 2026-07-09: 已按 create-story checklist 自检范围、AC、任务、Dev Notes、测试要求和越界项；无需外部依赖文档。
- 2026-07-09: dev-story 阶段先补失败用例，确认 observability module/admin endpoint 缺失及 query fallback log 未记录。
- 2026-07-09: 实现共享 `openviking/codeint/observability.py`，并将 build terminal 与 query fallback 事件接入 warning log 和 telemetry counters。
- 2026-07-09: 新增 admin-only resource-scoped `/api/v1/admin/code-intelligence/status`，委托 `CodeIndexService.read_query_readiness(...)`。
- 2026-07-09: 已运行 focused pytest、ruff、mypy、`git diff --check`；mypy 和完整 admin test caveat 见 Completion Notes。
- 2026-07-09: review follow-up 复现 HIGH redaction finding：credential-like provider metadata 在 admin status/build/query fallback tests 中先失败。
- 2026-07-09: 已将 Code Intelligence safe text 判断统一为 repeated URL decode + `casefold()`，并补充 credential-like、uppercase、encoded poison tests。
- 2026-07-09: review follow-up 验证完成：requested pytest 仅剩既有 legacy cleanup caveat，focused admin status/telemetry/ruff/focused mypy/`git diff --check` 通过。

### Implementation Plan

- 先用现有 resource service/codeint service/admin/telemetry 测试锁定 warning log、fallback、provider_not_found、redaction 和 summary 行为。
- 用一个窄 helper 生成安全事件 payload，并只把低基数字段写入 telemetry counter。
- 在 ResourceService 和 CodeIntelligenceService 的既有边界接入 helper，不改变 lifecycle、provider adapter、CLI/MCP/Bot 或稳定 DTO 合同。
- admin status 采用只读、资源级、授权保护 endpoint，返回既有 safe `ExternalCodeIndexStatus` JSON。
- Review follow-up 只收紧 redaction boundary：复用统一安全文本 helper，不改 lifecycle、admin endpoint scope、telemetry labels、CLI/MCP/Bot 或 Story 5.2/5.3 范围。

### Completion Notes List

- 由 `bmad-create-story` 创建为 ready-for-dev story artifact。
- Story 创建阶段仅限 story artifact 和 sprint tracking；未修改产品代码。
- 已确认 Epic 4 为 `done`、Epic 5 原为 `backlog`，首个 backlog story 是 `5-1-add-telemetry-and-admin-status`。
- 范围明确限定为 Code Intelligence operational visibility 的 telemetry/admin status。
- 已显式排除 Story 5.2 reindex/stale lifecycle、Story 5.3 provider compatibility regression suite、CLI/MCP/Bot 新功能，以及 Codegraph-backed `references`/`outline`。
- 已吸收 Epic 2 lifecycle/status/failure warning、Epic 3 stable service/API/fallback/redaction、Epic 4 stable CLI/native CLI/MCP/Bot 已完成现状。
- 实现了共享 Code Intelligence observability helper：build terminal 与 query fallback payload 均做 allowlist/redaction，包含 telemetry/request correlation，并仅按 event/status/reason/operation/provider 计数。
- `ResourceService._log_code_index_terminal_failure(...)` 已委托共享 helper，同时保留 `event=code_index_build_failed`、resource/account/provider/status/error/duration 等兼容字段。
- `CodeIntelligenceService` 已在 non-ready fallback 和 `provider_query_failed` fallback 记录安全 observability；`provider_not_found` 保持 OK empty 且不计 fallback。
- telemetry summary 新增 `code_intelligence` section，避免把 resource URI、symbol/query、path、snippet 或 error summary 写入 metric label。
- 新增 `GET /api/v1/admin/code-intelligence/status`，ROOT/ADMIN 授权、resource-scoped、可选 account scope，读取 `read_query_readiness(...)`，不扫描 workspace。
- ✅ Resolved review finding [HIGH]: provider/version/schema/capability redaction now rejects credential-like, uppercase, and repeatedly URL-encoded unsafe markers before admin status, build logs, query fallback logs, or observability scalar payloads can serialize them.
- `sanitize_code_index_status(...)` 现在也过滤 ready/non-terminal external status 的 provider version/schema/capabilities，避免 admin status 直接暴露 poison metadata。
- 未新增依赖，未改 CLI/MCP/Bot/provider-native parsing，未实现 reindex/stale lifecycle/query-time build/references/outline。
- 验证：story-focused pytest `113 passed`；ruff 通过；`git diff --check` 通过。
- Caveat：完整 `tests/server/test_admin_api.py` 当前 `147 passed / 1 failed`，失败为既有 `test_legacy_cleanup_removes_only_legacy_namespaces` legacy cleanup source-name 断言，和本 story admin status endpoint 无关。
- Caveat：mypy 仍失败 17 个既有类型问题，集中在 `openviking/telemetry/span_models.py`、`openviking/telemetry/tracer.py`、`openviking/service/resource_service.py`；本次新增 telemetry/admin 附近类型问题已收紧。
- Review follow-up 验证：targeted redaction tests `30 passed`；requested pytest `136 passed / 1 failed`，唯一失败仍是既有 `test_legacy_cleanup_removes_only_legacy_namespaces`；focused admin status tests `3 passed`；telemetry tests `13 passed`；ruff 通过；focused mypy 通过。

### File List

- `_bmad-output/implementation-artifacts/5-1-add-telemetry-and-admin-status.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `openviking/codeint/models.py`
- `openviking/codeint/observability.py`
- `openviking/codeint/service.py`
- `openviking/service/resource_service.py`
- `openviking/server/routers/admin.py`
- `openviking/telemetry/operation.py`
- `tests/codeint/test_models.py`
- `tests/codeint/test_service.py`
- `tests/service/test_resource_service_codeint.py`
- `tests/server/test_admin_api.py`
- `tests/telemetry/test_execution.py`
- `docs/agent-memory/log/2026-07-09-codeint-observability-admin-status.md`
- `docs/agent-memory/log/2026-07-09-codeint-redaction-review-fix.md`

### Change Log

- 2026-07-09: Created Story 5.1 `Add Telemetry And Admin Status` as `ready-for-dev` and advanced Epic 5 sprint tracking to `in-progress`.
- 2026-07-09: Implemented Story 5.1 Code Intelligence safe observability, telemetry summary counters, admin status endpoint, focused tests, and moved story to `review`.
- 2026-07-09: Addressed code review finding - 1 HIGH redaction item resolved; provider metadata and observability scalar filtering now rejects credential-like, uppercase, and URL-encoded unsafe markers while story remains `review`.

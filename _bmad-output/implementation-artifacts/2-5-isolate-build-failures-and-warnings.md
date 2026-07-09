---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 2.5: Isolate Build Failures And Warnings

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 OpenViking 用户，
我希望资源导入在 Codegraph 构建失败时仍然成功，
以便代码智能只是增强能力，而不是资源导入的硬依赖。

## Acceptance Criteria

1. Given `code_intelligence.enabled=true` and `code_intelligence.build_on_add_resource=true` for an eligible local code resource, when the provider build returns `failed` or `incompatible` during nested `code_intelligence.wait=true`, then `add_resource` still returns normal resource import success, includes `code_intelligence.status`, includes at least one sanitized user warning, and preserves existing `root_uri`/queue/watch/task behavior.
2. Given a provider, snapshot, promotion, lock, or lifecycle exception occurs after code index lifecycle starts, when terminal metadata is written, then `metadata.json` records a clear terminal `failed` or `incompatible` status with provider/resource context that is diagnostic enough for administrators and never records `ready`.
3. Given a build failure message, provider result, exception, or terminal metadata contains a local source path, temp upload path, OV data-dir workspace path, `.codegraph` path, raw stderr, or stack trace, when user-visible response/status/warnings are serialized, then those strings are absent and the response uses sanitized summaries only.
4. Given a build failure occurs in nested `code_intelligence.wait=false` background lifecycle, when the immediate `add_resource` response returns before the build finishes, then resource import remains successful with `code_intelligence.status=building`; the eventual failure writes sanitized terminal metadata and emits an admin warning log without failing the resource task.
5. Given code index lifecycle returns `failed`, `incompatible`, or catches an unexpected exception, when warning logs are emitted, then logs include safe diagnostic fields such as event name, resource URI, account ID if available, provider, provider version/schema if known, terminal status, sanitized error code/summary, request or telemetry ID if available, and duration if easy to capture; logs must not include raw local/workspace/temp paths, raw provider output, credentials, or stack traces.
6. Given code intelligence is disabled, `build_on_add_resource=false`, the import is unsupported for code indexing, or normal resource import itself returns an error, when `add_resource` runs, then Story 2.5 does not add new warning behavior that triggers a build, changes `missing` unsupported handling, or masks the original normal-import error.
7. Given this story is limited to build-failure isolation and warnings, when implementation is complete, then it does not implement Story 2.6 wait/stale semantics, Epic 3 stable query service/API/fallback contract, or Epic 4 CLI/MCP/Bot surfaces.

## Tasks / Subtasks

- [x] Lock failure behavior with focused tests before editing implementation (AC: 1, 2, 3, 4, 5)
  - [x] Add lifecycle-level tests that inject `ProviderBuildResult(status=failed|incompatible)` with unsafe `last_error.summary` strings and assert persisted metadata and external status are sanitized.
  - [x] Add service-level tests for nested `code_intelligence.wait=true` proving `add_resource` returns success plus sanitized `code_intelligence.warnings` when lifecycle returns `failed` or `incompatible`.
  - [x] Add service-level tests for nested `code_intelligence.wait=false` proving the immediate response remains `building`, the background terminal failure is persisted/logged, and no resource task is failed solely because code indexing failed.
  - [x] Use `caplog` or equivalent to assert warning logs contain safe fields and omit injected absolute/local/temp/workspace/provider paths.
- [x] Add a single sanitized warning/status helper for code index build outcomes (AC: 1, 3, 5)
  - [x] Reuse `ExternalCodeIndexStatus.warnings` instead of inventing a top-level warning field.
  - [x] Generate user warnings from status/error code allowlists, not from raw provider stdout/stderr or exception strings.
  - [x] Ensure `failed` and `incompatible` terminal statuses get a user-safe message such as "Code graph intelligence is unavailable for this resource; OpenViking search/read remain available."
  - [x] Preserve empty/no warning behavior for disabled code intelligence and unsupported imports unless existing behavior already returns a status payload.
- [x] Sanitize terminal metadata at the lifecycle boundary (AC: 2, 3)
  - [x] Ensure any `CodeIndexLastError` written into `InternalCodeIndexMetadata.last_error` has a safe `code`, safe `summary`, and optional `occurred_at`.
  - [x] Do not trust provider-returned `last_error.summary` blindly; sanitize or replace it before metadata persistence and external DTO creation.
  - [x] Keep internal `workspace_path` and `index_path` allowed only for `ready` metadata, and keep them excluded from `ExternalCodeIndexStatus`.
  - [x] Do not add raw exception text, `exc_info=True`, raw stderr, or stack traces to persisted metadata.
- [x] Emit admin warning logs for terminal build failures (AC: 2, 4, 5)
  - [x] Log terminal code index build failures from the lifecycle/resource-service boundary for both wait=true and background wait=false paths.
  - [x] Include safe structured context: `event=code_index_build_failed`, `resource_uri`, `account_id`, `provider`, `provider_version`, `schema_version`, `status`, `error_code`, `error_summary`, and `telemetry_id`/request ID when available.
  - [x] Never log original import `path`, staging workspace, active workspace, `.codegraph` path, raw provider output, raw exception string, or traceback in normal warning logs.
  - [x] Avoid duplicate noisy warnings for the same terminal status unless an unexpected service-level exception prevents lifecycle metadata from being written.
- [x] Preserve existing add-resource behavior and Story 2.4 boundaries (AC: 1, 4, 6, 7)
  - [x] Keep top-level `wait` semantics for semantic/vector queue work unchanged.
  - [x] Keep nested `code_intelligence.wait` behavior exactly as Story 2.4 implemented: wait=true awaits code index terminal status; wait=false schedules background lifecycle and returns `building`.
  - [x] Keep `_import_result_supports_code_index_build(...)` unsupported-resource gate intact; unsupported single-file/archive/deferred external parse paths should keep sanitized `missing` behavior.
  - [x] Do not start query-time indexing, mark stale, or add fallback query behavior.
- [x] Add regression coverage to existing test groups (AC: all)
  - [x] Extend `tests/codeint/test_lifecycle.py` for sanitized failed/incompatible metadata and warnings.
  - [x] Extend `tests/service/test_resource_service_codeint.py` for user response warnings, admin warning logs, wait=false background failure, and path redaction.
  - [x] Keep existing provider and metadata tests green: `tests/codeint/test_provider_codegraph.py`, `tests/codeint/test_index_service.py`, `tests/codeint/test_snapshot_builder.py`, and `tests/codeint/test_models.py`.
  - [x] If HTTP response shape changes only through existing add-resource result serialization, add a minimal `tests/server/test_api_resources.py` regression; otherwise keep HTTP route changes out of scope.
- [x] Update story record after implementation (AC: all)
  - [x] Record validation commands and results in this story.
  - [x] Update File List and Change Log.
  - [x] Keep product code changes limited to code index lifecycle/resource-service warning behavior and direct tests.
- [x] Review Follow-ups (AI)
  - [x] [AI-Review][HIGH] Sanitize terminal provider metadata fields (`provider_version`, `schema_version`, `capabilities`) and unsafe `last_error.code` before metadata persistence, external status serialization, and admin warning logs.

## Dev Notes

### Scope Boundary

- This story owns build-failure isolation, sanitized user warnings, terminal metadata clarity, and admin warning logs for add-resource code index builds.
- It may update `openviking/codeint/lifecycle.py`, `openviking/codeint/index_service.py`, `openviking/codeint/models.py`, and `openviking/service/resource_service.py` only as needed for sanitized warning/status/log behavior.
- It must not change resource import semantics: normal import success remains success; normal import failure remains the original failure.
- It must not implement Story 2.6 wait/stale semantics:
  - do not add stale transitions;
  - do not add fingerprint reuse/skipping policy;
  - do not make queries wait for builds;
  - do not start rebuilds from query paths.
- It must not implement Epic 3 stable query service/API:
  - no `/api/v1/code-intelligence/*` routes;
  - no symbol/definition/callers/callees/impact service surface;
  - no query fallback contract beyond add-resource warning/status metadata.
- It must not implement Epic 4 CLI/MCP/Bot:
  - no `ov code` or `ov codegraph` commands;
  - no MCP tools;
  - no Vikingbot tools or router changes.

### Current Code State From Stories 2.1-2.4

- `openviking/codeint/models.py` defines:
  - `CodeIntelligenceConfig(enabled=False, provider="codegraph", build_on_add_resource=True, wait=True)` with `extra="forbid"`;
  - `CodeIndexStatus`: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `CodeIndexLastError` for sanitized error summaries;
  - `CodeIndexFallback` with forbid-extra validation;
  - `InternalCodeIndexMetadata` with internal path fields;
  - `ExternalCodeIndexStatus` with allowlisted external fields and `warnings: list[str]`.
- `ExternalCodeIndexStatus.from_internal(...)` excludes `workspace_path`, `index_path`, `source_fingerprint`, and `resource_revision`. Use it instead of serializing internal metadata directly.
- `openviking/codeint/providers/codegraph.py` owns provider-native execution/parsing. Its normal `_error(...)` summaries are already sanitized and do not include raw stderr or local paths, but Story 2.5 should still treat provider-returned `CodeIndexLastError` as untrusted at the lifecycle boundary.
- `CodegraphProvider.build(...)` returns normalized `ProviderBuildResult` with `status`, provider version/schema/capabilities, `promotable`, timestamps, and optional `last_error`.
- `openviking/codeint/index_service.py` writes metadata atomically, validates `ready` metadata path evidence, records non-promotable provider terminal metadata, and promotes `builds/<build_id>/workspace` to `active/workspace`.
- `record_provider_terminal_metadata(...)` currently writes `provider_result.last_error` if present. Story 2.5 should ensure that persisted `last_error.summary` is safe even if the provider result or a fake test provider includes unsafe path text.
- `openviking/codeint/lifecycle.py::CodeIndexBuildLifecycle.build_for_resource(...)` currently:
  - writes `building` metadata before mutable work;
  - materializes source with `ResourceSnapshotBuilder`;
  - runs synchronous provider build through `asyncio.to_thread(...)`;
  - promotes ready/promotable results;
  - records failed/incompatible provider terminal metadata;
  - catches snapshot/promotion/unexpected exceptions and returns `failed` external status;
  - returns warnings only for lock contention, not for normal terminal failed/incompatible outcomes.
- `ResourceSnapshotBuilder` copies from the imported `viking://resources/...` materialized tree, filters provider/generated/build-cache files, writes a deterministic source manifest, and computes `source_fingerprint`.
- `ResourceService.add_resource(...)` currently:
  - normalizes `code_intelligence`;
  - preserves `build_index` for semantic/vector indexing;
  - calls `_apply_code_index_lifecycle_after_import(...)` only after successful `process_resource(...)` and queue wait handling;
  - returns `code_intelligence.status=missing` for unsupported import shapes;
  - returns `code_intelligence.status=building` and schedules `_run_code_index_lifecycle_background(...)` when nested wait is false;
  - returns the lifecycle's external status payload directly when nested wait is true.
- `ResourceService._execute_code_index_lifecycle(...)` catches unexpected lifecycle exceptions and logs a generic warning with `root_uri`, then returns sanitized `failed` status. It does not yet emit structured terminal warning logs for normal provider failed/incompatible outcomes.
- `openviking/server/routers/resources.py::AddResourceRequest` already accepts `code_intelligence` and forwards it to `service.resources.add_resource(...)`; HTTP response serialization already returns the service result through `response_from_result(...)`.

### Implementation Guidance

- Prefer one narrow sanitization/warning helper rather than scattered string literals. Candidate behavior:
  - input: `ExternalCodeIndexStatus` or `InternalCodeIndexMetadata`;
  - output: an external status with safe `warnings` and safe `last_error`;
  - implementation: use allowlisted error codes/statuses and generic summaries; never copy raw stdout/stderr/exception text into warnings.
- Treat these path families as forbidden in user-facing response/status/warning text and normal warning logs:
  - home/source checkout paths such as `/home/...`;
  - temp upload paths;
  - OV data-dir `code_indexes` paths;
  - `active/workspace`, `builds/<id>/workspace`, `.codegraph`, `metadata.json`, and `build.lock` internal paths;
  - backslash or drive-letter absolute paths if the sanitizer handles Windows-style strings.
- If a sanitizer is needed, keep it conservative and small:
  - replacement is acceptable, but preferred external text is generated from safe status/error codes;
  - never preserve path basenames if they came from raw local paths;
  - do not add a new dependency.
- User-visible warning text should be diagnostic but short. It should say that code graph intelligence is unavailable for this resource and that OpenViking search/read remains available.
- Admin warning logs should be structured where practical. Using `logger.warning("...", extra={...})` is preferable to interpolating many fields into a free-form string, as long as tests can assert the fields or serialized message are safe.
- Background wait=false failures cannot update the already-returned HTTP response. For that branch, "user/admin visible" means:
  - immediate response remains successful with `status=building`;
  - terminal metadata is available to later status surfaces;
  - admin warning log records the sanitized failure.
- Do not use `logger.exception(...)` or `exc_info=True` on normal Codegraph build failures. If a programmer error genuinely needs debug diagnosis, keep raw details out of warning logs and persisted/user-facing metadata.

### Testing Requirements

- Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py
uv run ruff check openviking/codeint openviking/service/resource_service.py tests/codeint tests/service/test_resource_service_codeint.py
git diff --check
```

- If `openviking/server/routers/resources.py` or API response tests are touched, also run:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_resources.py
uv run ruff check openviking/server/routers/resources.py tests/server/test_api_resources.py
```

- Test injection must include forbidden raw path strings in provider result summaries, exception messages, metadata candidates, and log assertions. The assertions should check user response, external status dump, persisted `last_error.summary`, and captured warning logs.
- Existing full-suite collection may still be blocked by unrelated optional test dependencies noted in Story 2.3/2.4. If that remains true, report the targeted validation and the unrelated full-suite blocker.

### Project Structure Notes

- Keep code intelligence behavior under `openviking/codeint/`.
- Keep add-resource integration in `openviking/service/resource_service.py`.
- Keep provider-native parsing and raw command handling in `openviking/codeint/providers/codegraph.py`; Story 2.5 should not parse provider-native JSON outside that adapter.
- Keep tests under `tests/codeint/` and `tests/service/`.
- Do not add product docs, CLI commands, MCP schemas, Bot tools, or new HTTP routers for this story.

### Previous Story Intelligence

- Story 2.1 established strict provider-neutral config and external status DTO redaction. Reuse `ExternalCodeIndexStatus.warnings` and `CodeIndexLastError` rather than adding ad hoc dictionaries.
- Story 2.1 review restored HTTP 400 `INVALID_ARGUMENT` validation behavior. Do not add route-specific validation special cases.
- Story 2.2 established the Codegraph provider adapter and sanitized provider error summaries. Keep provider-specific command assumptions inside `providers/codegraph.py`.
- Story 2.2 review hardening requires explicit version/schema/capability/path evidence before `ready`; do not loosen those checks to make warnings easier.
- Story 2.3 established OV-managed workspace, source snapshot, atomic metadata writes, active promotion rollback, and external status redaction. Reuse those primitives instead of duplicating workspace or metadata code.
- Story 2.3 review requires failed/incompatible terminal metadata to preserve any existing active workspace.
- Story 2.4 hooked add-resource after successful normal import, added wait=true/wait=false lifecycle behavior, gated unsupported imports to `missing`, and offloaded provider build through `asyncio.to_thread(...)`. Preserve these semantics.
- Story 2.4 clean review approved the current lifecycle hook and moved it to `done`; Story 2.5 should build on that implementation, not rework the hook shape.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- Current implementation context is primarily the uncommitted Story 2.1/2.2/2.3/2.4 worktree and BMAD artifacts. Do not revert unrelated modified or untracked files.
- Relevant carryover is conservative boundary handling: strict resource URI boundaries, path redaction, lock correctness, and test-backed safety.

### Latest Technical Information

- No new external package, SDK, or framework is required for this story.
- Use repo-verified contracts:
  - Codegraph provider evidence from Story 2.2: local `codegraph` `1.2.0`, extraction version `24`, JSON-capable `status`, `query`, `callers`, `callees`, and `impact`.
  - Pydantic V2 models already used in `openviking/codeint/models.py` and provider DTOs.
  - `StorageConfig.workspace` remains the OV data directory source for `CodeIndexService`.
- External documentation research is not needed because Story 2.5 is a repo-local behavior and safety story, not a dependency/API upgrade.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 2.5]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Index Workspace]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Required Epic 2 Implementation Contracts]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#State Transitions]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Failure Behavior]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Redaction Tests]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#5-warning-persistence]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-2-add-provider-probe-and-build-adapter.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-3-create-ov-managed-code-workspace-and-metadata.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-4-hook-add-resource-to-optional-index-build.md#Dev Notes]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/lifecycle.py]
- [Source: openviking/codeint/index_service.py]
- [Source: openviking/codeint/providers/codegraph.py]
- [Source: openviking/service/resource_service.py#ResourceService.add_resource]
- [Source: tests/codeint/test_lifecycle.py]
- [Source: tests/service/test_resource_service_codeint.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Implementation Plan

- Lock Story 2.5 behavior with focused red tests for unsafe provider/lifecycle summaries, terminal metadata, wait=true/wait=false response behavior, warning logs, and HTTP serialization.
- Centralize code index terminal status cleaning in `openviking.codeint.models`, then route lifecycle metadata persistence and external status serialization through the helper.
- Emit one safe structured admin warning from `ResourceService` for terminal `failed`/`incompatible` outcomes while preserving Story 2.4 import, queue, unsupported-resource, and background-build behavior.
- Re-run Story 2.1-2.5 codeint/resource/API regression tests, required ruff scope, `git diff --check`, and Agent Memory check before marking review.

### Debug Log References

- `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-create-story --key workflow`
- `sed -n '1,520p' .agents/skills/bmad-create-story/SKILL.md`
- `sed -n '1,260p' .agents/skills/bmad-create-story/discover-inputs.md`
- `sed -n '1,520p' .agents/skills/bmad-create-story/checklist.md`
- `sed -n '1,260p' _bmad/bmm/config.yaml`
- `sed -n '1,260p' _bmad-output/implementation-artifacts/sprint-status.yaml`
- `sed -n '1,520p' _bmad-output/planning-artifacts/epics.md`
- `sed -n '1,160p' _bmad-output/planning-artifacts/prd.md`
- `sed -n '1,160p' _bmad-output/planning-artifacts/architecture.md`
- `sed -n '1,160p' _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md`
- `sed -n '1,360p' docs/design/2026-07-08-codegraph-v1-contract-freeze.md`
- `sed -n '1,280p' _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md`
- `sed -n '1,240p' _bmad-output/specs/spec-codegraph-integration/operational-contract.md`
- `sed -n '1,280p' _bmad-output/specs/spec-codegraph-integration/path-security-budget.md`
- `sed -n '1,360p' _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md`
- `sed -n '1,380p' _bmad-output/implementation-artifacts/2-2-add-provider-probe-and-build-adapter.md`
- `sed -n '1,380p' _bmad-output/implementation-artifacts/2-3-create-ov-managed-code-workspace-and-metadata.md`
- `sed -n '1,360p' _bmad-output/implementation-artifacts/2-4-hook-add-resource-to-optional-index-build.md`
- `mcp__codegraph.codegraph_explore(projectPath=<project-root>, query="CodeIndexBuildLifecycle ResourceService.add_resource ...")`
- `mcp__codegraph.codegraph_explore(projectPath=<project-root>, query="openviking/codeint/lifecycle.py ...")`
- `mcp__codegraph.codegraph_explore(projectPath=<project-root>, query="openviking/codeint/models.py ...")`
- `mcp__codegraph.codegraph_explore(projectPath=<project-root>, query="openviking/codeint/index_service.py ...")`
- `sed -n '1,260p' openviking/codeint/models.py`
- `sed -n '1,260p' openviking/codeint/lifecycle.py`
- `sed -n '107,460p' openviking/codeint/index_service.py`
- `sed -n '1,260p' openviking/codeint/snapshot.py`
- `sed -n '1,660p' openviking/codeint/providers/codegraph.py`
- `sed -n '320,450p' openviking/service/resource_service.py`
- `sed -n '713,1146p' openviking/service/resource_service.py`
- `sed -n '1550,1580p' openviking/service/resource_service.py`
- `sed -n '1,260p' openviking/server/routers/resources.py`
- `sed -n '1,760p' tests/service/test_resource_service_codeint.py`
- `sed -n '1,260p' tests/codeint/test_lifecycle.py`
- `sed -n '1,360p' tests/codeint/test_index_service.py`
- `sed -n '1,220p' tests/codeint/test_snapshot_builder.py`
- `sed -n '1,520p' tests/codeint/test_provider_codegraph.py`
- `git log --oneline -5`
- `sed -n '1,260p' .agents/skills/bmad-dev-story/SKILL.md`
- `sed -n '261,520p' .agents/skills/bmad-dev-story/SKILL.md`
- `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-dev-story --key workflow`
- `sed -n '1,240p' AGENT_MEMORY.md`
- `sed -n '1,260p' _bmad/bmm/config.yaml`
- `sed -n '1,260p' _bmad-output/implementation-artifacts/2-5-isolate-build-failures-and-warnings.md`
- `sed -n '261,620p' _bmad-output/implementation-artifacts/2-5-isolate-build-failures-and-warnings.md`
- `sed -n '1,260p' _bmad-output/implementation-artifacts/sprint-status.yaml`
- `sed -n '1,260p' docs/agent-memory/architecture.md`
- `sed -n '1,260p' docs/agent-memory/pitfalls.md`
- `sed -n '1,260p' docs/agent-memory/workflows.md`
- `git status --short`
- `mcp__codegraph.codegraph_search(query="CodeIndexService ResourceService resource import build failure warnings")`
- `sed -n '1,280p' openviking/codeint/models.py`
- `sed -n '1,320p' openviking/codeint/lifecycle.py`
- `sed -n '1,520p' openviking/codeint/index_service.py`
- `sed -n '1,260p' openviking/codeint/providers/base.py`
- `sed -n '1,260p' tests/codeint/test_lifecycle.py`
- `sed -n '1,860p' tests/service/test_resource_service_codeint.py`
- `sed -n '320,475p' openviking/service/resource_service.py`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py -k 'sanitizes_failed_provider or sanitizes_incompatible_provider or terminal_failure_is_sanitized or background_terminal_failure or serializes_code_intelligence_warnings'`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py`
- `uv run ruff check openviking/codeint openviking/service/resource_service.py openviking/service/core.py openviking/utils/resource_processor.py openviking/server/routers/resources.py tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py`
- `git diff --check`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests --ignore=tests/oc2ov_test`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests --ignore=tests/oc2ov_test --ignore=tests/api_test --ignore=tests/integration/test_gemini_e2e.py`
- `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check`
- `sed -n '1,520p' .agents/skills/bmad-dev-story/SKILL.md`
- `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-dev-story --key workflow`
- `sed -n '1,260p' AGENT_MEMORY.md`
- `sed -n '1,260p' docs/agent-memory/index.md`
- `sed -n '1,260p' docs/agent-memory/log/2026-07-08-code-index-build-failure-isolation.md`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py -k 'sanitizes_failed_provider or sanitizes_incompatible_provider or terminal_failure_is_sanitized or background_terminal_failure'`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py -k 'terminal_status_sanitizer or sanitizes_failed_provider or sanitizes_incompatible_provider or terminal_failure_is_sanitized or background_terminal_failure'`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py`
- `uv run ruff check openviking/codeint openviking/service/resource_service.py openviking/service/core.py openviking/utils/resource_processor.py openviking/server/routers/resources.py tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py`
- `sed -n '1,260p' .agents/skills/bmad-code-review/SKILL.md`
- `sed -n '1,260p' .agents/skills/bmad-code-review/steps/step-01-gather-context.md`
- `sed -n '1,300p' .agents/skills/bmad-code-review/steps/step-02-review.md`
- `sed -n '1,360p' .agents/skills/bmad-code-review/steps/step-03-triage.md`
- `sed -n '1,420p' .agents/skills/bmad-code-review/steps/step-04-present.md`
- `git diff --check`

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 2.5 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses current repository implementation and completed Story 2.1/2.2/2.3/2.4 artifacts as source-of-truth context.
- Implemented centralized sanitized code index terminal status handling for `failed`/`incompatible` outcomes, including safe `last_error`, `ExternalCodeIndexStatus.warnings`, and removal of non-ready internal path fields.
- Isolated provider/lifecycle build failures from resource import success for nested wait=true and wait=false background paths; wait=false still returns immediate `building`.
- Added safe structured admin warning logs with `event=code_index_build_failed` and provider/resource/account/status/error/duration/telemetry fields, without raw paths, raw stderr, provider-native JSON, or stack traces.
- Added regression tests for lifecycle metadata/status sanitization, service response warnings/logging, background failure isolation, unsupported-resource preservation, and API warning serialization.
- ✅ Resolved review finding [HIGH]: terminal `failed`/`incompatible` provider metadata now uses allowlist/drop sanitization for `provider_version`, `schema_version`, `capabilities`, and unsafe `last_error.code` before metadata/status/log surfaces.
- Added direct model, lifecycle, and service regressions injecting unsafe provider metadata and asserting persisted metadata, external response, and admin warning logs do not expose raw local paths, `.codegraph`, stderr markers, or provider-native JSON.
- Validation passed for the Story 2.1-2.5 targeted regression suite (`107 passed`), required ruff scope, `git diff --check`, and Agent Memory check.
- Clean review closeout completed: independent reviewer returned `Approve` with no actionable findings; Story 2.5 status moved to `done` and sprint tracking synced to `done`.
- Full `tests` regression is blocked by unrelated local environment/collection issues: missing pytest-html hook support for `tests/oc2ov_test`, missing `psutil`, missing `google.genai`, and CLI tests requiring a valid OpenViking API key/service state.

### File List

- `_bmad-output/implementation-artifacts/2-5-isolate-build-failures-and-warnings.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-08-code-index-build-failure-isolation.md`
- `openviking/codeint/__init__.py`
- `openviking/codeint/index_service.py`
- `openviking/codeint/lifecycle.py`
- `openviking/codeint/models.py`
- `openviking/service/resource_service.py`
- `tests/codeint/test_models.py`
- `tests/codeint/test_lifecycle.py`
- `tests/server/test_api_resources.py`
- `tests/service/test_resource_service_codeint.py`

### Change Log

- 2026-07-08: Created Story 2.5 with code index build failure isolation, sanitized warning/status/log behavior, current implementation context, and status `ready-for-dev`.
- 2026-07-08: Implemented Story 2.5 build-failure isolation, sanitized terminal metadata/status/warnings, structured admin warning logs, regression coverage, and moved status to `review`.
- 2026-07-08: Addressed code review finding - sanitized terminal provider metadata fields and unsafe error codes before metadata persistence, external status, and warning-log serialization.
- 2026-07-08: Clean code review approved with no actionable findings; moved Story 2.5 and sprint status to `done`.

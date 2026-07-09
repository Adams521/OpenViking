---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 2.4: Hook add_resource To Optional Index Build

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

As an OpenViking user,
I want `add_resource` to optionally build code intelligence for local code directories,
so that later code queries are fast.

## Acceptance Criteria

1. Given a local directory resource with `code_intelligence.enabled=true` and `code_intelligence.build_on_add_resource=true`, when `ResourceService.add_resource` completes normal resource import successfully, then normal import remains usable and the code index lifecycle is started from the imported resource tree.
2. Given `code_intelligence.wait=true`, when an enabled build-on-add code index lifecycle starts, then `add_resource` awaits a terminal code index status of `ready`, `failed`, or `incompatible` after normal resource ingestion work; this nested wait must not change the existing top-level `wait` semantic/vector queue behavior.
3. Given `code_intelligence.wait=false`, when an enabled build-on-add code index lifecycle starts, then `add_resource` schedules the code index build without blocking normal resource import completion and does not start any query-time indexing.
4. Given `code_intelligence.enabled=false` or `code_intelligence.build_on_add_resource=false`, when `add_resource` runs with any nested `code_intelligence.wait` value, then no code index build is triggered by the nested wait setting.
5. Given `enqueue_git_add_resource` handles an async Git import, when it passes normalized `code_intelligence` options into the background `add_resource` task, then code index lifecycle execution happens only after the background resource import succeeds and must not run during target preflight/reservation.
6. Given a non-local, single-file, externally parsed, or otherwise unsupported resource path for code indexing, when `add_resource` runs, then resource import does not fail because of code intelligence; code index status remains `missing` or a sanitized non-ready terminal status, and no raw local/workspace/provider path is returned.
7. Given Codegraph build, snapshot, lock, promotion, or provider compatibility fails during this hook, when `add_resource` returns, then the resource remains imported and usable, terminal metadata is written when lifecycle work started, and any returned warning/status data is sanitized and limited to this story's needs.

## Tasks / Subtasks

- [x] Add a narrow code index build lifecycle coordinator (AC: 1, 2, 3, 6, 7)
  - [x] Add a small orchestration boundary under `openviking/codeint/` that composes existing `CodeIndexService`, `ResourceSnapshotBuilder`, and `CodegraphProvider`.
  - [x] Keep provider-native command execution inside `openviking/codeint/providers/codegraph.py`; the new coordinator should consume normalized provider result models only.
  - [x] Flow: resolve/create layout, acquire `build.lock`, create staging workspace, materialize source snapshot from `VikingFS`, call provider build, promote ready/promotable result, or record failed/incompatible terminal metadata.
  - [x] If the per-resource lock is already held, do not run a second writer. Return current metadata or a safe `building`/non-ready status according to the minimal hook behavior; do not implement broader Story 2.6 wait/stale semantics.
  - [x] Ensure failed staging directories are cleaned best-effort without deleting an existing active workspace.
- [x] Hook `ResourceService.add_resource` after successful normal import (AC: 1, 2, 3, 4, 6, 7)
  - [x] Normalize `code_intelligence` with existing `normalize_code_intelligence_config(...)`; preserve current default behavior of disabled code intelligence.
  - [x] Trigger lifecycle only when `enabled=true` and `build_on_add_resource=true`.
  - [x] Use the returned `root_uri` from successful resource processing as the source resource URI for snapshot materialization.
  - [x] Do not start lifecycle before `process_resource(...)` succeeds; if normal import returns `{"status": "error"}`, leave code intelligence untouched.
  - [x] Preserve existing semantic/vector `build_index`, `wait`, queue telemetry, reason-memory linking, watch management, and task tracking behavior.
  - [x] For `code_intelligence.wait=true`, await only the code index lifecycle terminal result after normal ingestion. For `wait=false`, schedule lifecycle in a managed background task and keep a reference in `_background_tasks` so shutdown cleanup behavior remains consistent.
- [x] Preserve `enqueue_git_add_resource` behavior (AC: 5)
  - [x] Continue passing the normalized `code_intelligence` object through `add_kwargs`.
  - [x] Do not invoke `CodeIndexService`, `ResourceSnapshotBuilder`, or `CodegraphProvider` during Git preflight, target planning, task creation, or queued stage setup.
  - [x] Ensure `_run_add_resource_task(... wait=True ...)` still lets the shared `add_resource` hook perform lifecycle work only after the Git resource import result is successful.
  - [x] If code index lifecycle fails in the background task, the task may carry sanitized code-intelligence status/warning metadata, but the resource import must not be failed solely because Codegraph failed.
- [x] Handle unsupported resources without turning code intelligence into a hard dependency (AC: 4, 6, 7)
  - [x] Treat disabled build-on-add, unsupported resource shapes, absent materialized directory trees, source snapshot failures caused by unsupported input, and unavailable provider paths as non-fatal to resource import.
  - [x] Use the existing `CodeIndexStatus` enum only. This story should normally produce or preserve `missing`, `building`, `ready`, `failed`, or `incompatible`; do not add an `unsupported` enum, and do not implement `stale` transitions here unless a later correct-course explicitly changes the scope.
  - [x] Return or persist only sanitized `CodeIndexLastError` / `ExternalCodeIndexStatus` allowlist fields. Do not expose `workspace_path`, `index_path`, source checkout paths, temp upload paths, raw stderr, or stack traces.
  - [x] Keep warning/log output minimal: enough to show code graph build did not block import and OV search/read remain available. Full Story 2.5 failure warning UX and telemetry productization stays out of scope.
- [x] Add focused regression tests (AC: all)
  - [x] Add lifecycle-coordinator tests with fake `VikingFS`/provider results for ready promotion, provider failed/incompatible terminal metadata, lock contention, snapshot failure, and staging cleanup.
  - [x] Add `ResourceService.add_resource` tests proving disabled and `build_on_add_resource=false` configs do not call lifecycle even when nested `wait=true`.
  - [x] Add service tests proving enabled local directory import starts lifecycle after successful `process_resource(...)` and uses `root_uri` from the import result.
  - [x] Add tests for nested `code_intelligence.wait=true` awaiting lifecycle terminal result and `wait=false` scheduling background lifecycle without blocking resource import.
  - [x] Add `enqueue_git_add_resource`/`_run_add_resource_task` coverage proving normalized config is passed to the background add-resource path and no build occurs before import success.
  - [x] Add unsupported/non-local/single-file coverage proving import success is preserved and external status/warnings contain no absolute paths.
  - [x] Keep Story 2.1/2.2/2.3 tests green.
- [x] Preserve story boundaries and records (AC: all)
  - [x] Do not implement Story 2.5 full warning UX, CLI/API response productization, or telemetry/admin status beyond minimal sanitized metadata needed by this hook.
  - [x] Do not implement Story 2.6 stale detection, query fallback/wait policy, or resource mutation stale transitions.
  - [x] Do not add Epic 3 stable query service/API routes or Epic 4 CLI/MCP/Bot surfaces.
  - [x] Record validation commands and file list in this story after implementation.
- [x] Review Follow-ups (AI)
  - [x] [AI-Review][MEDIUM] Gate code index lifecycle so unsupported/non-code imports return sanitized `missing` status without calling lifecycle/provider build.
  - [x] [AI-Review][MEDIUM] Offload synchronous provider build from `CodeIndexBuildLifecycle` so `code_intelligence.wait=false` background builds do not block the event loop.

## Dev Notes

### Scope Boundary

- This story connects the existing add-resource code path to the optional Epic 2 code index build lifecycle.
- It is allowed to add a small lifecycle coordinator and to update `ResourceService.add_resource` / `enqueue_git_add_resource` integration points.
- It must not change product code during story creation. During implementation, keep product diffs limited to this hook and its direct tests.
- It must not implement stable code query APIs, Bot tools, MCP tools, CLI commands, stale query behavior, or the full user-facing warning UX.
- Code intelligence remains an enhancement. Normal resource import, semantic/vector indexing, watch setup, task tracking, and OV search/read fallback must keep working if Codegraph is missing, incompatible, or fails.

### Current Code State From Stories 2.1, 2.2, And 2.3

- `openviking/codeint/models.py` defines the public config and status contract:
  - `CodeIntelligenceConfig(enabled=False, provider="codegraph", build_on_add_resource=True, wait=True)` with `extra="forbid"`;
  - `CodeIndexStatus`: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `CodeIndexLastError`, `CodeIndexFallback`, `InternalCodeIndexMetadata`, and allowlist-based `ExternalCodeIndexStatus`.
- `normalize_code_intelligence_config(...)` already normalizes `None`, dicts, and existing model instances.
- `openviking/server/routers/resources.py::AddResourceRequest` already accepts `code_intelligence` and forwards it to `service.resources.add_resource(...)`.
- `ResourceService.add_resource(...)` and `enqueue_git_add_resource(...)` already accept `code_intelligence`, normalize it, and keep it separate from `build_index`.
- Current `ResourceService.add_resource(..., build_index=True)` still means semantic/vector indexing. Do not reuse `build_index` for Codegraph enablement.
- `enqueue_git_add_resource(...)` already normalizes code intelligence and includes it in `add_kwargs` for `_run_add_resource_task(...)`.
- `openviking/codeint/providers/base.py` provides `CodeIntelligenceProvider`, `ProviderBuildRequest`, `ProviderBuildResult`, and `ProviderProbe`.
- `CodegraphProvider.build(...)` only accepts staging workspaces shaped like `<code_index_root>/<account>/<resource>/builds/<build_id>/workspace` and returns normalized `ready`, `failed`, or `incompatible` results.
- `CodegraphProvider.probe(...)` requires explicit Codegraph path evidence under `workspace/.codegraph`; do not loosen this to the older sibling `active/.codegraph` planning shape.
- `CodeIndexService` already resolves `<ov-data-dir>/code_indexes/<account>/<resource>/`, creates `active/workspace`, `builds/`, `metadata.json`, and `build.lock`, writes metadata atomically, validates `ready` metadata path evidence, records terminal provider metadata, and promotes staging workspaces to active.
- `ResourceSnapshotBuilder` already materializes source from `VikingFS` using `LS_ALL_NODES` and `read_file_bytes(...)`, filters generated/provider/build-cache files, emits a deterministic manifest, and computes `source_fingerprint`.

### Existing File Surfaces To Update

- Likely new file:
  - `openviking/codeint/lifecycle.py` or another small orchestration module under `openviking/codeint/`.
- Likely update files:
  - `openviking/codeint/__init__.py` to export the lifecycle coordinator only if it becomes a stable internal boundary.
  - `openviking/service/resource_service.py` to trigger lifecycle after successful add-resource import and to schedule background lifecycle work.
  - `tests/codeint/test_lifecycle.py` or equivalent.
  - `tests/service/test_resource_service_codeint.py` or an existing focused service test module.
  - `tests/server/test_api_resources.py` only if response/status shape needs a minimal regression; HTTP pass-through is already covered.
- Files that should not be modified for this story:
  - `openviking/server/routers/code_intelligence.py`
  - `bot/vikingbot/...`
  - MCP endpoint/tool code
  - Rust CLI command surfaces under `crates/ov_cli/...`
  - Existing AST `/api/v1/code/outline|search|expand` routes

### Implementation Guidance

- Prefer a small explicit API, for example:
  - `CodeIndexBuildLifecycle.build_for_resource(resource_uri, ctx, wait: bool)`;
  - internal helper for `start_background_build(...)` if needed by `ResourceService`.
- Build IDs should be deterministic enough for tests and collision-safe enough for concurrent runs, such as timestamp/UUID based values accepted by `_SAFE_BUILD_ID`.
- The lifecycle coordinator should not read the original `path` checkout. It must use the imported `root_uri` and `ResourceSnapshotBuilder` so the source snapshot follows OpenViking's resource visibility and storage behavior.
- The hook should run after `result = await self._resource_processor.process_resource(...)` and after `result.get("status") != "error"`.
- For `wait=false`, schedule a background task and add it to `ResourceService._background_tasks`, matching existing background-task cleanup style.
- For `wait=true`, await lifecycle completion but treat lifecycle exceptions as sanitized code-intelligence status/warnings, not as normal import failure, unless the exception is a programmer error before lifecycle can safely normalize it.
- Do not mark an existing `ready` index stale in this story unless the new lifecycle coordinator needs a minimal non-ready guard to avoid false-ready during rebuild. Full stale trigger semantics are Story 2.6 / Epic 5 work.
- Repeated add-resource behavior may rebuild for now when enabled; source-fingerprint reuse/skipping can be added only if it is already straightforward with existing metadata and does not expand into stale semantics.
- If lifecycle starts, write `building` before mutable build work while holding `build.lock`, then `ready`, `failed`, or `incompatible`. If lifecycle is skipped because disabled or unsupported, do not invent a new status.
- Warning/log strings must be sanitized summaries. Use resource URI, provider name, status, and error code; do not include local absolute paths, temp upload paths, OV data-dir paths, provider raw output, or stack traces.

### Architecture And Contract Requirements

- Public enablement field is `code_intelligence`, not `codegraph`.
- V1 provider is only `codegraph`.
- Query paths must never start builds. This story only touches add-resource lifecycle.
- Code indexes live under `OpenVikingConfig.storage.workspace / "code_indexes"` through `CodeIndexService`; never under the imported resource tree or user checkout.
- Snapshot source is the imported OpenViking resource materialized tree, not the original path.
- `ExternalCodeIndexStatus.from_internal(...)` is the external allowlist path; do not serialize `InternalCodeIndexMetadata` to user-facing responses.
- Current implementation converged Codegraph index evidence to `active/workspace/.codegraph`, despite older planning text mentioning sibling `active/.codegraph`.

### Previous Story Intelligence

- Story 2.1 established strict forbid-extra config parsing and separated `code_intelligence` from semantic/vector `build_index`. Preserve that separation in every service and test assertion.
- Story 2.1 review follow-ups restored existing HTTP 400 `INVALID_ARGUMENT` validation behavior. Do not reintroduce route-specific validation special cases.
- Story 2.2 established the minimal provider adapter. Do not expand provider stable query operations here.
- Story 2.2 hardening requires explicit command-specific JSON capability evidence, explicit workspace/index path evidence, and sanitized provider errors.
- Story 2.3 established workspace/materialization/metadata primitives and active promotion rollback behavior. Reuse those APIs instead of duplicating workspace, manifest, lock, or metadata code.
- Story 2.3 review follow-ups require snapshot listing entries to remain exact canonical children of the resource URI, ready metadata paths to be validated on write/read, promotion to avoid false-ready states, and failed/incompatible provider results to persist terminal metadata while preserving existing active workspace.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- Relevant implementation guidance is mostly in the current uncommitted Story 2.1/2.2/2.3 worktree and BMAD artifacts, not in older committed history.
- The useful carryover from recent history is conservative boundary handling: readonly/resource boundaries, path redaction, and lock correctness need tests.

### Latest Technical Information

- No new package or SDK is required for this story.
- Use local/repo-verified contracts from the completed stories:
  - Codegraph provider evidence from Story 2.2: local `codegraph` `1.2.0`, extraction version `24`, JSON-capable `status`, `query`, `callers`, `callees`, and `impact`.
  - Pydantic V2 model style already used in `openviking/codeint/models.py` and provider DTOs.
  - `StorageConfig.workspace` is the resolved OV data directory used by `CodeIndexService`.

### Testing Requirements

- Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py
uv run ruff check openviking/codeint openviking/service/resource_service.py tests/codeint tests/service/test_resource_service_codeint.py
git diff --check
```

- If the implementation updates HTTP response shape, also run:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_resources.py
uv run ruff check openviking/server/routers/resources.py tests/server/test_api_resources.py
```

- Normal tests should use fake providers/fake `VikingFS` for lifecycle behavior; do not require real Codegraph in standard CI.
- Keep existing Story 2.1/2.2/2.3 tests green. Full-suite collection may still be blocked by unrelated optional test dependencies noted in Story 2.3; report that gap if still present.

### Project Structure Notes

- Keep lifecycle orchestration inside `openviking/codeint/`.
- Keep add-resource integration in `openviking/service/resource_service.py`; avoid pushing Codegraph-specific logic into HTTP route models or parser/resource processor internals.
- Keep provider-specific behavior in `openviking/codeint/providers/codegraph.py`.
- Keep tests focused under `tests/codeint/` and service-level tests under `tests/service/`.
- Do not update product documentation or agent memory for the create-story task itself; implementation may update memory only if behavior/workflow changes materially.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 2.4]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Index Workspace]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Required Epic 2 Implementation Contracts]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Enablement]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#add_resource Lifecycle]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#1-enablement-naming]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#State machine, locking, and atomic metadata]
- [Source: _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-2-add-provider-probe-and-build-adapter.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-3-create-ov-managed-code-workspace-and-metadata.md#Dev Notes]
- [Source: openviking/service/resource_service.py#ResourceService.add_resource]
- [Source: openviking/service/resource_service.py#ResourceService.enqueue_git_add_resource]
- [Source: openviking/codeint/index_service.py#CodeIndexService]
- [Source: openviking/codeint/snapshot.py#ResourceSnapshotBuilder]
- [Source: openviking/codeint/providers/codegraph.py#CodegraphProvider]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- Red phase: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` failed during collection because `CodeIndexBuildLifecycle` did not exist yet.
- Green/refactor: focused lifecycle/service tests passed after adding `CodeIndexBuildLifecycle` and the `ResourceService.add_resource` hook.
- Full regression attempt: `uv run pytest -q -p no:cacheprovider -o addopts=''` is blocked by existing `pytest-html` hook validation in `tests/oc2ov_test/conftest.py`; retry excluding that directory is blocked by missing optional dependencies `psutil` and `google.genai`. A broader exclusion run was interrupted after several minutes with many unrelated failures already visible outside this Story scope.
- Review continuation red phase: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/service/test_resource_service_codeint.py` failed because single-file imports still returned `code_intelligence.status=ready`, proving unsupported imports could still trigger lifecycle.
- Review continuation green/refactor: focused service tests passed after gating lifecycle to repository/supported import metadata and returning sanitized `missing` for unsupported shapes.
- Review validation: Story 2.4 codeint/service/API pytest group passed with `100 passed, 4 warnings`; required Ruff command passed; `git diff --check` passed.
- Retry review red phase: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/service/test_resource_service_codeint.py::test_wait_false_background_provider_build_does_not_block_add_resource_response` failed because a blocking fake provider forced `add_resource()` to wait until fallback release.
- Retry review green/refactor: the new blocking-provider service regression passed after moving synchronous provider build execution to `asyncio.to_thread(...)`; focused lifecycle/service tests passed with `19 passed, 4 warnings`.
- Retry review validation: Story 2.4 codeint/service/API pytest group passed with `101 passed, 4 warnings`; required Ruff command passed; `git diff --check` passed; agent memory check passed.
- Clean review closeout: independent BMAD code review returned `Approve` with no actionable findings; Story 2.4 status and sprint tracking moved to `done`.

### Implementation Plan

- Add `CodeIndexBuildLifecycle` under `openviking/codeint/` as the narrow orchestration boundary around `CodeIndexService`, `ResourceSnapshotBuilder`, and provider build results.
- Hook `ResourceService.add_resource` after successful `process_resource(...)` and preserve existing top-level semantic/vector queue wait behavior.
- Return minimal sanitized `ExternalCodeIndexStatus` payloads for enabled build-on-add paths, with `missing` for deferred external parse and `building` for nested wait=false background builds.
- Add focused lifecycle and service regression tests for promotion, terminal failures, lock contention, snapshot failure, disabled config, nested wait behavior, and Git enqueue preflight boundaries.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Implemented `CodeIndexBuildLifecycle` with non-blocking failure behavior, lock contention handling, staging cleanup, ready promotion, and sanitized failed/incompatible terminal metadata.
- Hooked `ResourceService.add_resource` to run code index lifecycle only after successful normal import and only for `code_intelligence.enabled && build_on_add_resource`.
- Preserved nested semantics: top-level `wait` still controls semantic/vector queues; nested `code_intelligence.wait` controls only code index lifecycle waiting.
- Kept Git preflight/target planning free of code index work; normalized `code_intelligence` continues through `add_kwargs` into the background add-resource path.
- Added Story 2.4 tests and agent memory log for the new lifecycle behavior.
- Resolved review finding [MEDIUM]: unsupported/non-code/single-file/temp/deferred external-parse imports now return sanitized `missing` code-intelligence status without invoking lifecycle/provider build; repository imports remain eligible through `source_format="repository"` or explicit `code_index_supported=True`.
- Resolved retry review finding [MEDIUM]: synchronous provider builds now run via `asyncio.to_thread(...)`, so `code_intelligence.wait=false` background Codegraph builds do not block the event loop or `add_resource()` response completion.
- Closed clean BMAD code review after `Approve` verdict with no actionable findings; Story 2.4 is complete.

### File List

- `_bmad-output/implementation-artifacts/2-4-hook-add-resource-to-optional-index-build.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-08-add-resource-code-index-lifecycle-hook.md`
- `docs/agent-memory/log/2026-07-08-code-index-lifecycle-supported-import-gate.md`
- `docs/agent-memory/log/2026-07-08-code-index-provider-build-thread-offload.md`
- `openviking/codeint/__init__.py`
- `openviking/codeint/lifecycle.py`
- `openviking/service/core.py`
- `openviking/service/resource_service.py`
- `openviking/utils/resource_processor.py`
- `tests/codeint/test_lifecycle.py`
- `tests/service/test_resource_service_codeint.py`

### Change Log

- 2026-07-08: Created Story 2.4 with add-resource optional code index build lifecycle hook context and status `ready-for-dev`.
- 2026-07-08: Implemented Story 2.4 add-resource optional code index build lifecycle hook and moved status to `review`.
- 2026-07-08: Addressed code review findings - 1 item resolved; unsupported import shapes now skip lifecycle/provider build and report sanitized `missing`.
- 2026-07-08: Addressed retry code review findings - 1 item resolved; provider build now runs off the event loop for wait=false background lifecycle execution.
- 2026-07-08: Clean code review approval closeout; Story 2.4 and sprint tracking moved to `done`.

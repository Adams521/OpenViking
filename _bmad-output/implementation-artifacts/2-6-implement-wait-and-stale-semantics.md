---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 2.6: Implement wait And stale Semantics

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 OpenViking 客户端，
我希望 `add_resource` 的顶层 `wait`、嵌套 `code_intelligence.wait`、索引 `building/stale` 状态和 query-readiness 语义可预测，
以便代码查询永远不会在用户不知情时触发隐藏索引构建。

## Acceptance Criteria

1. Given top-level `add_resource(wait=true)`, when `code_intelligence.enabled=false` or `code_intelligence.build_on_add_resource=false`, then completion only follows existing normal resource ingestion and semantic/vector queue wait behavior; nested `code_intelligence.wait` must not trigger, schedule, or wait for a code index build.
2. Given nested `code_intelligence.wait=true`, when code intelligence is enabled, build-on-add is enabled, and the imported resource is eligible for code indexing, then `add_resource` waits for code index terminal status `ready`, `failed`, or `incompatible` after normal import/queue wait; it must not return `building` for this nested wait path, including lock-contention cases where another lifecycle build is already running.
3. Given nested `code_intelligence.wait=false`, when code intelligence is enabled, build-on-add is enabled, and the imported resource is eligible, then `add_resource` returns normal resource success with `code_intelligence.status=building` without waiting for provider build completion, and any background build failure remains isolated as Story 2.5 specifies.
4. Given a valid existing `ready` metadata record with `source_fingerprint`, when a later add-resource/rebuild lifecycle observes the same filtered source fingerprint, then the lifecycle returns the existing `ready` status and must not call provider build, mark stale, or overwrite ready metadata unnecessarily.
5. Given a valid existing `ready` metadata record with `source_fingerprint`, when a later add-resource/rebuild lifecycle observes a different filtered source fingerprint or an explicit resource revision mismatch, then metadata is marked `stale` before any rebuild attempt can promote new `ready` metadata; stale status must not expose `workspace_path`, `index_path`, raw source paths, or provider output externally.
6. Given an index status is `missing`, `building`, `stale`, `failed`, or `incompatible`, when an internal query-readiness/status helper is invoked by future Epic 3 service code, then it returns safe status/fallback metadata and warnings without starting snapshot materialization, provider build, provider query, or rebuild.
7. Given existing resource reindex/watch/content-mutation flows will be integrated later, when this story completes, then it provides only the Epic 2 lifecycle/status foundation needed by those flows: explicit stale marking and fingerprint/revision comparison primitives. It must not implement a global `ov code reindex`, stable query service/API, CLI, MCP, Bot, or new watcher.
8. Given Story 2.6 changes lifecycle semantics, when tests run, then Story 2.1-2.5 regression coverage for config validation, provider adapter, workspace metadata, add-resource hook, failure isolation, unsupported-resource `missing`, and warning redaction remains green.

## Tasks / Subtasks

- [x] Lock final wait behavior with regression tests (AC: 1, 2, 3, 8)
  - [x] Add/extend `tests/service/test_resource_service_codeint.py` cases proving top-level `wait=true` with disabled code intelligence or `build_on_add_resource=false` performs only queue wait and never calls the code index lifecycle.
  - [x] Add a nested `code_intelligence.wait=true` lock-contention test: if one build is already running, the request must wait for terminal metadata/status rather than returning `building`.
  - [x] Preserve nested `code_intelligence.wait=false` tests proving immediate response remains `building` and provider build work does not block the event loop.
  - [x] Verify unsupported/single-file/archive/deferred external-parse imports keep sanitized `missing` behavior and never start lifecycle because of any wait flag.
- [x] Add stale/fingerprint lifecycle primitives (AC: 4, 5, 7)
  - [x] Extend `CodeIndexService` with a narrow stale-marking API, for example `mark_stale(...)`, that writes `status=stale` atomically under `build.lock` and preserves only safe provider/resource context.
  - [x] Add a narrow metadata comparison helper, for example `needs_rebuild(existing_metadata, source_fingerprint, resource_revision=None)`, that treats invalid/malformed/missing ready evidence as non-ready and never creates false `ready`.
  - [x] Keep `source_fingerprint` derived from `ResourceSnapshotBuilder`'s filtered source manifest. Do not use original checkout path, temp upload path, raw mtime, or unfiltered directory hash.
  - [x] If `resource_revision` is unavailable in current import/reindex surfaces, keep it optional and test the fingerprint path first; do not invent a public revision API.
- [x] Update build lifecycle orchestration without adding query surfaces (AC: 2, 4, 5, 7)
  - [x] Teach `CodeIndexBuildLifecycle.build_for_resource(...)` or a small adjacent helper to distinguish nested wait policy from background fire-and-forget policy.
  - [x] For nested wait=true, if lock contention occurs, wait for terminal status by observing metadata under the existing workspace layout, respecting the request timeout if it is passed through; never start a second writer.
  - [x] After snapshot materialization computes the new fingerprint, compare against existing valid ready metadata before provider build. Reuse unchanged ready indexes; mark changed ready indexes `stale` before entering `building`.
  - [x] For nested wait=false, keep the immediate `ExternalCodeIndexStatus(status=building)` response and let the background lifecycle perform the fingerprint/stale/build sequence.
  - [x] Preserve Story 2.5 sanitization: terminal `failed`/`incompatible` warnings, metadata, and admin logs must still use safe summaries and allowlisted provider fields.
- [x] Add query-readiness/status foundation only (AC: 6, 7)
  - [x] Add an internal helper under `openviking/codeint/` that reads current metadata and returns an `ExternalCodeIndexStatus` or small readiness DTO for future query service use.
  - [x] Map non-ready statuses to safe fallback reasons, e.g. `code_index_missing`, `code_index_building`, `code_index_stale`, `code_index_failed`, `provider_incompatible`.
  - [x] Assert this helper does not call `ResourceSnapshotBuilder`, `CodegraphProvider.build`, provider query operations, `ResourceService.add_resource`, or any reindex executor.
  - [x] Do not add `/api/v1/code-intelligence/*`, stable `ov code`, MCP tools, Vikingbot tools, or provider query methods in this story.
- [x] Add focused regression coverage (AC: all)
  - [x] Extend `tests/codeint/test_index_service.py` for `stale` metadata write/read, external redaction, malformed ready fallback, unchanged fingerprint reuse decision, and changed fingerprint stale decision.
  - [x] Extend `tests/codeint/test_lifecycle.py` for reuse of unchanged ready index, stale-before-rebuild on changed fingerprint, terminal wait under lock contention, and background wait=false behavior.
  - [x] Extend `tests/service/test_resource_service_codeint.py` for top-level wait vs nested wait separation and timeout/terminal status behavior if timeout is plumbed through.
  - [x] Keep existing provider/snapshot/model tests green; add assertions that no raw local path, `.codegraph`, `active/workspace`, `builds/`, `metadata.json`, or `build.lock` appears in external stale/readiness payloads.
- [x] Preserve story boundaries and records (AC: 7, 8)
  - [x] Do not modify `openviking/server/routers/code_intelligence.py` or add it in this story.
  - [x] Do not modify Bot, MCP, Rust CLI, or stable CLI command surfaces.
  - [x] Do not implement provider stable query operations (`symbols`, `definition`, `callers`, `callees`, `impact`) beyond metadata/query-readiness status.
  - [x] Update this story's Dev Agent Record, File List, Change Log, and sprint tracking after implementation.

### Review Follow-ups (AI)

- [x] [AI-Review][HIGH] Ensure `wait_for_terminal=True` under `build.lock` contention waits for the active writer to release the lock before reading final terminal metadata, so old `ready` metadata cannot be returned as the current build result.
- [x] [AI-Review][MEDIUM] Ensure Git URL top-level `wait=false` fast path returns sanitized `code_intelligence.status=building` when code intelligence build-on-add is enabled, including nested `code_intelligence.wait=false`.

## Dev Notes

### Scope Boundary

- This story completes Epic 2 lifecycle semantics only.
- It owns final add-resource wait semantics, stale/fingerprint status transitions, and internal query-readiness foundation.
- It does not own Epic 3 stable `CodeIntelligenceService`, HTTP API, query result normalization, path-mapped code evidence, or fallback response productization.
- It does not own Epic 4 CLI/MCP/Bot consumption or trusted native Codegraph CLI.
- It does not own Epic 5 full resource watcher/reindex integration, telemetry dashboards, cleanup/quota, or compatibility suite.
- Query paths must never build or rebuild indexes. This story may expose a read-only status/readiness helper, but that helper must not invoke snapshot materialization or provider commands.

### Current Code State From Stories 2.1-2.5

- `openviking/codeint/models.py` currently defines:
  - `CodeIntelligenceConfig(enabled=False, provider="codegraph", build_on_add_resource=True, wait=True)` with `extra="forbid"`;
  - `CodeIndexStatus`: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `CodeIndexLastError`, `CodeIndexFallback`, `InternalCodeIndexMetadata`, and `ExternalCodeIndexStatus`.
- `InternalCodeIndexMetadata` already has `source_fingerprint` and optional `resource_revision`; `ExternalCodeIndexStatus.from_internal(...)` intentionally excludes those internals plus `workspace_path` and `index_path`.
- `sanitize_code_index_status(...)` and `sanitize_code_index_metadata(...)` centralize terminal `failed`/`incompatible` warning/status cleanup. Reuse them; do not add raw provider output to user-visible stale/readiness payloads.
- `openviking/codeint/providers/codegraph.py` owns all Codegraph-native execution, JSON parsing, version/schema/capability checks, and provider path validation. Do not move provider-native parsing into lifecycle or service code.
- `CodeIndexService` currently resolves `<OpenVikingConfig.storage.workspace>/code_indexes/<account>/<resource>/`, creates `active/workspace`, `builds/`, `metadata.json`, and `build.lock`, validates `ready` metadata, writes metadata atomically, records terminal provider metadata, and promotes staging workspaces.
- `ResourceSnapshotBuilder` materializes source from the imported `viking://resources/...` tree, filters generated/provider/build-cache files, writes a deterministic source manifest, and computes `source_fingerprint`.
- `CodeIndexBuildLifecycle.build_for_resource(...)` currently writes `building`, materializes a staging snapshot, runs synchronous provider build via `asyncio.to_thread(...)`, promotes ready results, records failed/incompatible terminal metadata, and returns sanitized external status.
- Current lock-contention behavior in `CodeIndexBuildLifecycle` returns `building` immediately. Story 2.6 must refine this for nested `code_intelligence.wait=true` so a waiting caller receives terminal status.
- `ResourceService.add_resource(...)` currently:
  - normalizes `code_intelligence`;
  - keeps semantic/vector `build_index` separate from code intelligence;
  - applies code index lifecycle only after successful normal import and queue wait handling;
  - gates eligible imports to `source_format="repository"` or explicit `code_index_supported=True`;
  - returns sanitized `missing` for unsupported import shapes;
  - returns immediate `building` and schedules `_run_code_index_lifecycle_background(...)` for nested wait=false;
  - logs terminal failed/incompatible code index builds with safe structured fields.

### Architecture And Contract Requirements

- Public enablement stays `code_intelligence`, not `codegraph`.
- V1 provider remains only `codegraph`.
- Top-level `add_resource.wait` controls normal import and semantic/vector queue behavior only.
- Nested `code_intelligence.wait` controls only code index build completion and only when `enabled=true` plus `build_on_add_resource=true`.
- Terminal code index build statuses are `ready`, `failed`, and `incompatible`.
- Non-terminal or unavailable statuses (`missing`, `building`, `stale`, `failed`, `incompatible`) are not queryable indexes. Query-readiness must return status/fallback metadata without starting build work.
- V1 stale status is conservative: no stale code evidence, no stale-but-labeled results, no query-triggered rebuild.
- Ready metadata is valid only when `active/workspace`, `active/workspace/.codegraph`, and `source_fingerprint` evidence are present and validated by `CodeIndexService`.
- Metadata writes must continue using temp-file write, flush/fsync best effort, and atomic rename. A partial or malformed `metadata.json` must never be treated as `ready`.
- If a second build cannot acquire `build.lock`, it must not write metadata or run provider build. It may wait according to explicit nested wait policy or return current `building` status for background/non-waiting paths.

### Existing File Surfaces To Update

- Likely update files:
  - `openviking/codeint/index_service.py` for stale marking, fingerprint/revision comparison, and query-readiness metadata helpers.
  - `openviking/codeint/lifecycle.py` for wait policy, unchanged-fingerprint reuse, stale-before-rebuild, and lock-contention terminal wait.
  - `openviking/codeint/models.py` only if a small forbid-extra readiness/fallback DTO is needed.
  - `openviking/codeint/__init__.py` only if new internal lifecycle/status helpers should be exported.
  - `openviking/service/resource_service.py` only to pass nested wait/timeout policy into lifecycle or to adapt existing helper calls.
  - `tests/codeint/test_index_service.py`, `tests/codeint/test_lifecycle.py`, `tests/service/test_resource_service_codeint.py`.
- Files that should not be modified for this story:
  - `openviking/server/routers/code_intelligence.py` and existing AST `/api/v1/code/*` routes.
  - Bot or MCP code under `bot/` or MCP surfaces.
  - Rust CLI command surfaces under `crates/`.
  - Provider stable query methods unless strictly limited to test fakes proving they are not called.

### Implementation Guidance

- Prefer explicit small APIs over broad services. Possible shapes:
  - `CodeIndexService.mark_stale(layout, metadata, reason, lock=...)`;
  - `CodeIndexService.read_query_readiness(layout)` or `status_for_query(...)`;
  - `CodeIndexService.needs_rebuild(metadata, source_fingerprint, resource_revision=None)`;
  - `CodeIndexBuildLifecycle.build_for_resource(..., wait_for_terminal: bool, timeout: float | None = None)`.
- Reuse existing `CodeIndexBuildLock`; do not add a dependency.
- If polling metadata for terminal wait, keep the polling interval small and bounded, clean up state on cancellation, and do not busy-spin.
- If timeout is plumbed from `ResourceService.add_resource(timeout=...)`, preserve existing queue wait semantics and avoid consuming timeout twice in a surprising way. If exact remaining-time accounting is not implemented, document and test the chosen behavior.
- For unchanged fingerprint reuse, require existing metadata to be valid `ready`; invalid `ready` metadata already falls back to `missing` through `read_metadata(...)` and should not be reused.
- For changed fingerprint, write `stale` before `building` so a concurrent status/readiness check cannot use old ready evidence.
- Stale metadata may retain safe provider version/schema/capabilities and old `source_fingerprint` internally, but external status must not expose internal paths or raw provider diagnostics.
- Do not add a global scan/rebuild command. Future Epic 5 can call the stale/readiness primitives from resource-scoped reindex/watch hooks.

### Previous Story Intelligence

- Story 2.1 established provider-neutral config, strict Pydantic forbid-extra validation, and allowlist external status DTOs. Preserve this model boundary.
- Story 2.2 established the minimal provider adapter and verified Codegraph `1.2.0`, extraction version `24`, JSON-capable `status`, `query`, `callers`, `callees`, and `impact`. Do not expand into stable query parsing in this story.
- Story 2.3 established OV-managed workspace/materialization/metadata primitives, `workspace/.codegraph` index evidence, atomic metadata writes, and promotion rollback. Reuse those APIs instead of duplicating layout, manifest, or lock code.
- Story 2.4 hooked `add_resource` after successful normal import, gated unsupported imports to `missing`, and moved provider build off the event loop for wait=false background builds. Preserve those behaviors.
- Story 2.5 centralized sanitized terminal status/warnings and safe structured admin warning logs. Preserve warning redaction and do not leak local paths in stale/readiness payloads.
- Current worktree contains uncommitted Story 2.1-2.5 implementation artifacts and product changes. Treat current files as the source of truth and do not revert unrelated changes.

### Git Intelligence Summary

- Recent committed history before this BMAD code-intelligence work:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- The actionable implementation guidance for Story 2.6 is in the current uncommitted Story 2.1-2.5 worktree and BMAD artifacts, not the older commits.
- Useful carryover from recent work: readonly/resource boundaries, path redaction, lock correctness, and event-loop non-blocking behavior require tests.

### Latest Technical Information

- No new external package, SDK, or framework is required for this story.
- Use repo-verified contracts rather than external documentation:
  - Pydantic V2 models already used in `openviking/codeint/models.py`.
  - Codegraph provider behavior already isolated in `openviking/codeint/providers/codegraph.py`.
  - `StorageConfig.workspace` remains the source for OV-managed `code_indexes`.
- External documentation research is not needed because this story is an internal lifecycle semantics and safety story, not a dependency/API upgrade.

### Testing Requirements

- Minimum focused validation after implementation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py
uv run ruff check openviking/codeint openviking/service/resource_service.py tests/codeint tests/service/test_resource_service_codeint.py
git diff --check
```

- If `openviking/server/routers/resources.py` or HTTP response shape changes, also run:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_resources.py
uv run ruff check openviking/server/routers/resources.py tests/server/test_api_resources.py
```

- Full `tests` may still be blocked by unrelated optional environment issues observed in Story 2.5: missing pytest-html hook support for `tests/oc2ov_test`, missing `psutil`, missing `google.genai`, and CLI tests requiring a valid OpenViking API key/service state. Report that gap if still present.

### Project Structure Notes

- Keep lifecycle/status helpers under `openviking/codeint/`.
- Keep add-resource integration in `openviking/service/resource_service.py`.
- Keep provider-specific behavior in `openviking/codeint/providers/codegraph.py`.
- Keep tests under `tests/codeint/` and `tests/service/`.
- Do not add product docs, CLI commands, MCP schemas, Bot tools, or new HTTP routers in Story 2.6.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 2.6]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#State Machine]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Constraints]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Enablement]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#State Transitions]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Query Interaction]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#add_resource Lifecycle]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Rebuild and Staleness]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#7-stale-behavior]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#State machine, locking, and atomic metadata]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-2-add-provider-probe-and-build-adapter.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-3-create-ov-managed-code-workspace-and-metadata.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-4-hook-add-resource-to-optional-index-build.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-5-isolate-build-failures-and-warnings.md#Dev Notes]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/index_service.py]
- [Source: openviking/codeint/lifecycle.py]
- [Source: openviking/codeint/snapshot.py]
- [Source: openviking/codeint/providers/base.py]
- [Source: openviking/codeint/providers/codegraph.py]
- [Source: openviking/service/resource_service.py#ResourceService.add_resource]
- [Source: tests/codeint/test_index_service.py]
- [Source: tests/codeint/test_lifecycle.py]
- [Source: tests/service/test_resource_service_codeint.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- Red test confirmation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_index_service.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` initially failed on missing Story 2.6 APIs/policy wiring.
- Focused post-implementation validation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_index_service.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py` -> `45 passed`.
- Regression validation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py` -> `117 passed`.
- Review follow-up red confirmation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_lifecycle.py::test_lifecycle_wait_contention_ignores_old_ready_until_writer_releases_lock tests/service/test_resource_service_codeint.py::test_git_url_wait_false_returns_building_code_index_status` -> `2 failed` before review fixes.
- Review follow-up focused validation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_lifecycle.py::test_lifecycle_wait_contention_ignores_old_ready_until_writer_releases_lock tests/service/test_resource_service_codeint.py::test_git_url_wait_false_returns_building_code_index_status` -> `2 passed`.
- Review follow-up regression validation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py tests/codeint/test_lifecycle.py tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py` -> `119 passed`.
- Required lint: `uv run ruff check openviking/codeint openviking/service/resource_service.py openviking/service/core.py openviking/utils/resource_processor.py openviking/server/routers/resources.py tests/codeint tests/service/test_resource_service_codeint.py tests/server/test_api_resources.py` -> `All checks passed!`.
- Whitespace check: `git diff --check` -> passed.
- Agent memory check: `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` -> passed.
- Clean review closeout: independent reviewer returned `Verdict: Approve` with no actionable findings; provided validation evidence was `119 passed, 4 warnings`, ruff passed, and `git diff --check` passed.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 2.6 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses the current repository implementation and completed Story 2.1-2.5 artifacts as source-of-truth context.
- Implemented final nested `code_intelligence.wait` policy: waiting callers observe terminal metadata under lock contention, while wait=false callers keep immediate `building` and background lifecycle isolation.
- Added `CodeIndexService.mark_stale(...)`, `needs_rebuild(...)`, stale metadata/status sanitization, and read-only `read_query_readiness(...)` fallback status foundation.
- Updated lifecycle to reuse unchanged valid ready indexes by filtered `source_fingerprint`, mark changed ready indexes stale before rebuild, and avoid provider rebuild when fingerprint evidence is unchanged.
- Extended codeint/resource-service regression coverage for top-level vs nested wait separation, stale/fingerprint transitions, lock-contention terminal wait, query-readiness fallback redaction, unsupported import `missing`, and Story 2.1-2.5 regressions.
- Resolved review finding [HIGH]: `wait_for_terminal=True` lock-contention wait now waits for the active writer to release `build.lock` before reading terminal metadata, preventing stale old `ready` metadata from being returned as the current build result.
- Resolved review finding [MEDIUM]: Git URL top-level `wait=false` fast path now returns sanitized `code_intelligence.status=building` when code intelligence build-on-add is enabled, covering nested `code_intelligence.wait=false`.
- Clean review approved with no actionable findings; Story 2.6 closed as `done`.

### File List

- `_bmad-output/implementation-artifacts/2-6-implement-wait-and-stale-semantics.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-08-code-index-wait-stale-semantics.md`
- `openviking/codeint/index_service.py`
- `openviking/codeint/lifecycle.py`
- `openviking/codeint/models.py`
- `openviking/service/resource_service.py`
- `tests/codeint/test_index_service.py`
- `tests/codeint/test_lifecycle.py`
- `tests/service/test_resource_service_codeint.py`

### Change Log

- 2026-07-08: Created Story 2.6 with final wait semantics, stale/fingerprint/query-readiness lifecycle foundation, current implementation context, and status `ready-for-dev`.
- 2026-07-08: Implemented Story 2.6 wait/stale/fingerprint/readiness lifecycle foundation, added regression coverage and memory log, and moved status to `review`.
- 2026-07-08: Addressed code review findings - 2 items resolved; kept Story 2.6 and sprint status at `review`.
- 2026-07-08: Clean review approved with no actionable findings; marked Story 2.6 and Epic 2 complete.

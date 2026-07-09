---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 2.3: Create OV Managed Code Workspace And Metadata

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

As an OpenViking operator,
I want per-resource index workspaces in the OV data directory,
so that indexes are lifecycle-owned by OV and not tied to user source checkouts.

## Acceptance Criteria

1. Given a local directory resource and a selected materialization strategy, when an index workspace is created, then it creates an OV-managed per-resource layout under `<ov-data-dir>/code_indexes/<account>/<resource>/` with `active/workspace`, `builds/`, `metadata.json`, and `build.lock`.
2. Given the existing Story 2.2 provider guard, when provider-facing workspaces are created or promoted, then Codegraph index evidence is compatible with `workspace/.codegraph` and the implementation does not require, trust, or expose a sibling `active/.codegraph` path.
3. Given source materialization runs, when a source snapshot is produced, then it is copied from the imported OpenViking resource materialized tree, filters OV/generated/provider/internal files, writes a deterministic manifest, and computes `source_fingerprint` from the filtered manifest.
4. Given metadata is written, when status is read after success, failure, or process interruption, then partial JSON is never treated as `ready` and terminal metadata can be read as `missing`, `building`, `ready`, `failed`, or `incompatible`.
5. Given concurrent builds target the same resource, when the per-resource `build.lock` is held, then a second build cannot concurrently write the same workspace or metadata and can only observe/report the current metadata foundation.
6. Given metadata is exposed externally, when status DTOs are serialized, then absolute workspace/index paths and OV data-dir paths are not returned to untrusted clients.

## Tasks / Subtasks

- [x] Add code index workspace and lifecycle foundation (AC: 1, 2, 4, 5)
  - [x] Create `openviking/codeint/index_service.py` or an equivalent small lifecycle module for path resolution, workspace layout creation, metadata read/write, and lock ownership.
  - [x] Resolve `code_index_root` from `OpenVikingConfig.storage.workspace / "code_indexes"`; do not place code indexes under the imported resource tree or user checkout.
  - [x] Derive filesystem-safe account/resource components from `ctx.account_id` and `resource_uri` using deterministic slug-plus-hash behavior; never use raw URI path segments directly as filesystem paths.
  - [x] Create `<root>/<account>/<resource>/active/workspace`, `<root>/<account>/<resource>/builds/`, `<root>/<account>/<resource>/metadata.json`, and `<root>/<account>/<resource>/build.lock`.
  - [x] Ensure staging workspaces use `<root>/<account>/<resource>/builds/<build_id>/workspace` so `ProviderBuildRequest(code_index_root=<root>, staging_workspace=<...>)` passes Story 2.2 provider validation.
  - [x] Add a per-resource lock abstraction backed by `build.lock` using stdlib/local filesystem primitives; do not add a dependency.
- [x] Add source snapshot materialization and manifest generation (AC: 1, 3)
  - [x] Implement `ResourceSnapshotBuilder` or an equivalent boundary that enumerates the already-imported resource tree via `VikingFS`, not the original local checkout or temp upload path.
  - [x] Use `VikingFS.ls(..., node_limit=LS_ALL_NODES, show_all_hidden=True, ctx=ctx)` and `VikingFS.read_file_bytes(..., ctx=ctx)` or equivalent storage APIs so the snapshot follows OpenViking resource visibility and storage behavior.
  - [x] Copy bytes into the staging `workspace/` with stable relative paths and parent directory creation.
  - [x] Filter `.codegraph/**`, `.abstract.md`, `.overview.md`, `.relations.json`, `_system`, `tasks`, `.path.ovlock`, `.exact.ovlock.*`, `.redirect.json`, `.sync_log.json`, `metadata.json`, `build.lock`, and obvious build/cache/output directories.
  - [x] Emit a deterministic source manifest containing at least `relative_path`, `size`, `sha256`, and source classification/filter summary.
  - [x] Compute `source_fingerprint` as a stable hash over sorted manifest entries.
- [x] Implement atomic metadata persistence (AC: 4, 6)
  - [x] Reuse `InternalCodeIndexMetadata` for persisted metadata and add only narrowly needed fields if the manifest/build lifecycle requires them.
  - [x] Persist internal `workspace_path` and `index_path` only in internal metadata; external status must continue through `ExternalCodeIndexStatus.from_internal(...)`.
  - [x] Write `metadata.json` through temp-file write, flush/fsync best effort, and `os.replace`/atomic rename.
  - [x] Treat unreadable, missing, malformed, or partially written metadata as `missing` or safe non-ready status; never coerce malformed metadata into `ready`.
  - [x] Record `checked_at`, `built_at`, `source_fingerprint`, `resource_revision` if available, `provider_version`, `schema_version`, `capabilities`, and sanitized `last_error` when provided by provider results.
- [x] Add active promotion primitives without invoking provider build (AC: 1, 2, 4)
  - [x] Provide a small API that can promote a validated staging workspace to `active/workspace` only after caller supplies a promotable provider result and valid metadata inputs.
  - [x] Ensure promotion is atomic from the perspective of readers: no reader should observe `ready` metadata before the active workspace and provider index are in place.
  - [x] Preserve or safely replace the previous `active/` only after the new staging workspace is ready; avoid unbounded orphan staging directories on failure.
  - [x] Do not call `CodegraphProvider.build()` from `add_resource` or resource reindex in this story.
- [x] Add focused tests (AC: all)
  - [x] Add `tests/codeint/test_index_service.py` and/or `tests/codeint/test_snapshot_builder.py` with fake `VikingFS`/tmp-path fixtures.
  - [x] Test layout creation and `ProviderBuildRequest` staging path compatibility with `CodegraphProvider`'s guard shape.
  - [x] Test manifest determinism, fingerprint stability, byte-copy behavior, and filter rules for OV generated files, provider metadata, internal lock files, and build/cache directories.
  - [x] Test atomic metadata write/read and malformed/partial metadata fallback to a non-ready status.
  - [x] Test lock contention prevents concurrent metadata/workspace writers.
  - [x] Test `ExternalCodeIndexStatus` serialization still excludes `workspace_path`, `index_path`, source checkout paths, and OV data-dir paths.
- [x] Preserve story boundaries and update records (AC: all)
  - [x] Do not modify `ResourceService.add_resource`, HTTP routes, CLI, MCP, Bot, or stable query service for this story unless a tiny import/export is unavoidable.
  - [x] Do not implement failure isolation warnings, wait/stale semantics, or query/API/CLI/Bot/MCP surfaces.
  - [x] Record validation commands and file list in this story after implementation.
- [x] Review Follow-ups (AI)
  - [x] [AI-Review][HIGH] Reject `VikingFS.ls()` entries whose advertised URI is not the exact canonical child of the currently materialized resource URI, and cover outside-resource and redirect-like entries.
  - [x] [AI-Review][HIGH] Validate `ready` metadata workspace/index paths on write and read so the workspace is the managed `active/workspace` and index evidence is under `active/workspace/.codegraph`.
  - [x] [AI-Review][HIGH] Make active promotion write non-ready metadata before workspace swap, keep backup until ready metadata succeeds, and roll back active plus terminal metadata on promotion errors.
  - [x] [AI-Review][MEDIUM] Persist terminal failed/incompatible provider metadata for non-promotable provider results while preserving any existing active workspace.

## Dev Notes

### Scope Boundary

- This story creates the OV-managed workspace/materialization/metadata foundation only.
- It may add a `CodeIndexService`/snapshot/metadata module and tests, but it must not hook lifecycle execution into `add_resource`; Story 2.4 owns optional build scheduling.
- It must not implement user-visible failure warnings; Story 2.5 owns warnings and failure isolation surfaces.
- It must not implement nested `code_intelligence.wait`, stale behavior, or query fallback semantics; Story 2.6 owns those.
- It must not add `/api/v1/code-intelligence/*`, stable `ov code`, trusted `ov codegraph`, MCP tools, Vikingbot tools, or provider stable query operations; those belong to Epic 3/4.

### Current Code State From Stories 2.1 And 2.2

- `openviking/codeint/models.py` already defines:
  - `CodeIntelligenceConfig` with `extra="forbid"`;
  - `CodeIndexStatus`: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `CodeIndexLastError`, `CodeIndexFallback`, `InternalCodeIndexMetadata`, and allowlist-based `ExternalCodeIndexStatus`.
- `ExternalCodeIndexStatus.from_internal(...)` intentionally excludes `workspace_path`, `index_path`, `source_fingerprint`, and `resource_revision`.
- `ResourceService.add_resource(...)` and `enqueue_git_add_resource(...)` accept a separate optional `code_intelligence` parameter, but current code only normalizes and carries it; it does not act on it.
- `ResourceService.add_resource(..., build_index=True)` still means semantic/vector indexing. Do not reuse it for Codegraph.
- `openviking/codeint/providers/base.py` already defines `ProviderBuildRequest(code_index_root: Path, staging_workspace: Path, rebuild_existing: bool = False)` and normalized provider probe/build result models.
- `CodegraphProvider.build()` only accepts staging workspaces shaped like `<code_index_root>/<account>/<resource>/builds/<build_id>/workspace`.
- `CodegraphProvider.probe()` accepts active or staging workspaces shaped like `<code_index_root>/<account>/<resource>/active/workspace` or `builds/<build_id>/workspace`.
- Story 2.2 retry review converged provider readiness to Codegraph's actual workspace-local index location: provider status must show `workspace/.codegraph`, not sibling `active/.codegraph`. Do not loosen this guard in Story 2.3.

### Architecture And Contract Requirements

- Code index root is `<ov-data-dir>/code_indexes`, where `<ov-data-dir>` maps to `OpenVikingConfig.storage.workspace` in current config code.
- Per-resource layout:

```text
<ov-data-dir>/code_indexes/
  <account_id_or_safe_key>/
    <resource_id_or_hash>/
      active/
        workspace/
          .codegraph/        # provider-created by Codegraph init/index
      builds/
        <build_id>/
          workspace/
      metadata.json
      build.lock
```

- Older planning text mentions sibling `active/.codegraph`; current Story 2.2 implementation rejects sibling index path evidence. Treat `workspace/.codegraph` as the provider-compatible implementation detail unless a later correct-course explicitly revises Story 2.2.
- Snapshot source is the imported OpenViking resource materialized tree, not:
  - the user's local checkout path;
  - a temp upload path;
  - a provider-native path;
  - an existing source checkout `.codegraph`.
- `source_fingerprint` is the stable hash of the filtered manifest, not the raw directory mtime and not the original checkout path.
- Metadata writes must not expose false-ready states. Write `building` before mutable lifecycle work only when holding `build.lock`; write `ready` only after active workspace and provider index are atomically in place.

### Existing File Surfaces To Update

- Likely new files:
  - `openviking/codeint/index_service.py`
  - `openviking/codeint/snapshot.py` or a colocated snapshot helper if the service file would become too large
  - `tests/codeint/test_index_service.py`
  - `tests/codeint/test_snapshot_builder.py` if snapshot tests are split
- Likely update files:
  - `openviking/codeint/__init__.py` only to export stable lifecycle foundation names.
  - `openviking/codeint/models.py` only if narrowly needed for manifest/build metadata fields.
  - `tests/codeint/test_models.py` only if model fields or external status behavior changes.
- Files that should not be modified for this story:
  - `openviking/service/resource_service.py`
  - `openviking/server/routers/resources.py`
  - `openviking/server/routers/code_intelligence.py`
  - `openviking_cli/...` command surfaces
  - `bot/vikingbot/...`
  - MCP endpoint/tool code

### Implementation Guidance

- Prefer small, explicit APIs:
  - `resolve_workspace(resource_uri, account_id)`;
  - `create_staging_workspace(resource_uri, account_id, build_id)`;
  - `materialize_snapshot(resource_uri, staging_workspace, ctx)`;
  - `read_metadata(...)`;
  - `write_metadata_atomic(...)`;
  - `promote_staging_to_active(...)`.
- Keep provider execution outside the snapshot/metadata service. The provider adapter should remain callable by later lifecycle code, not hidden inside a builder that also imports resources.
- Use `pathlib.Path`, `os.replace`, and stdlib hashing. Do not add dependencies.
- Use UTC timestamps consistent with existing provider result timestamps.
- Use Pydantic V2 models and `extra="forbid"` for any serialized model.
- Keep path handling fail-closed:
  - reject `..`, absolute, empty, query/fragment-like, or backslash relative paths in manifest/result mapping helpers;
  - never echo rejected raw paths in external warnings or status.
- If a source file is unreadable through `VikingFS`, record a filtered/skipped manifest reason or fail the snapshot build with sanitized internal metadata. Do not silently mark the index `ready` with missing source bytes.
- Avoid broad cleanup/quota policy in this story. It is enough to remove the current failed staging directory best-effort and keep future GC possible.

### Testing Requirements

- Normal tests should use `tmp_path`, fake `VikingFS`, and fake provider results; do not require real Codegraph.
- Keep existing Story 2.1/2.2 tests passing:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py
```

- Suggested Story 2.3 validation:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py
uv run ruff check openviking/codeint tests/codeint
git diff --check
```

- Add `tests/codeint/test_snapshot_builder.py` to the pytest command if snapshot tests are split.

### Previous Story Intelligence

- Story 2.1 established strict model/config parsing and external status redaction. Reuse `InternalCodeIndexMetadata` and `ExternalCodeIndexStatus` instead of adding ad hoc dictionaries.
- Story 2.1 review follow-ups restored HTTP validation status behavior and removed `ResourceService` task tracker caching. Do not touch those surfaces for this story.
- Story 2.2 established provider probe/build as a minimal adapter boundary. Do not expand it into stable query operations.
- Story 2.2 hardening added these constraints that Story 2.3 must preserve:
  - missing capability fields do not imply capability support;
  - provider readiness requires explicit absolute workspace and index path evidence;
  - command capability probing requires command-specific JSON-capable help;
  - provider index path evidence must be under `workspace/.codegraph`;
  - provider-native parsing remains inside `openviking/codeint/providers/codegraph.py`.
- The current worktree contains other active changes and untracked Story 2.1/2.2 artifacts. Work with the current files as the source of truth and do not revert unrelated changes.

### Git Intelligence Summary

- Recent committed history before the BMAD code-intelligence work is not the primary implementation guide for Story 2.3. The relevant implementation patterns are in the current worktree and Story 2.1/2.2 artifacts.
- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- The useful carryover is conservative safety posture: path redaction, readonly boundaries, and lock correctness must be tested rather than assumed.

### Latest Technical Information

- No new external package or SDK is required for this story.
- Use current local/repo-verified contracts:
  - Codegraph provider evidence from Story 2.2: local `codegraph` `1.2.0`, extraction version `24`, JSON-capable `status`, `query`, `callers`, `callees`, and `impact`.
  - Pydantic V2 model patterns already used in `openviking/codeint/models.py`.
  - `StorageConfig.workspace` is the resolved OV data directory for local storage.

### Project Structure Notes

- Keep the code intelligence lifecycle boundary under `openviking/codeint/`.
- Keep tests under `tests/codeint/`.
- Do not store code index metadata under `viking://resources/...`; it belongs to the OV data directory sidecar area.
- Do not update product docs or agent memory in this story unless implementation materially changes a long-lived workflow; the create-story task itself only updates this BMAD story artifact and sprint tracking.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 2.3]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Index Workspace]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Required Epic 2 Implementation Contracts]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Resolved V1 Decisions]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Workspace Materialization Contract]
- [Source: _bmad-output/specs/spec-codegraph-integration/architecture-decisions.md#Index Ownership]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Path Mapping]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#2-workspace-materialization]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#State machine, locking, and atomic metadata]
- [Source: _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/2-2-add-provider-probe-and-build-adapter.md#Dev Notes]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/providers/base.py]
- [Source: openviking/codeint/providers/codegraph.py]
- [Source: openviking/storage/viking_fs.py#_uri_to_path]
- [Source: openviking_cli/utils/config/storage_config.py#StorageConfig]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- TDD red check: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py` failed during collection because `CodeIndexService`/`ResourceSnapshotBuilder` exports did not exist yet.
- Green/refactor checks:
  - `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py` -> `10 passed, 4 warnings`
  - `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py` -> `38 passed, 4 warnings`
  - `uv run ruff check openviking/codeint tests/codeint` -> `All checks passed!`
  - `git diff --check` -> passed with no output.
  - Agent memory check: `test -f docs/agent-memory/log/2026-07-08-code-index-workspace-lifecycle.md && rg "code-index-workspace-lifecycle" docs/agent-memory/index.md docs/agent-memory/log/2026-07-08-code-index-workspace-lifecycle.md` -> log file exists and index links to it.
- Full-regression attempts:
  - `uv run pytest -q -p no:cacheprovider -o addopts=''` -> collection blocked by `PluginValidationError: unknown hook 'pytest_html_report_title'` from `tests/oc2ov_test/conftest.py`.
  - `uv run pytest -q -p no:cacheprovider -o addopts='' --ignore=tests/oc2ov_test` -> collection blocked by missing optional/test dependencies: `ModuleNotFoundError: No module named 'psutil'` in `tests/api_test` and `ImportError: cannot import name 'genai' from 'google'` in `tests/integration/test_gemini_e2e.py`.
- Review continuation red check: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py` -> expected failures before fixes: `6 failed, 10 passed, 4 warnings`.
- Review continuation validation:
  - `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py` -> `16 passed, 4 warnings`
  - `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py` -> `44 passed, 4 warnings`
  - `uv run ruff check openviking/codeint tests/codeint` -> `All checks passed!`
  - `git diff --check` -> passed with no output.
  - Agent memory check: `rg "Review Follow-ups|44 passed|code-index-workspace-lifecycle" _bmad-output/implementation-artifacts/2-3-create-ov-managed-code-workspace-and-metadata.md docs/agent-memory/index.md docs/agent-memory/log/2026-07-08-code-index-workspace-lifecycle.md` -> updated memory log contains review follow-ups and index link remains present.
- Clean review closeout:
  - Independent code review verdict: `Approve`; actionable findings: none.
  - Review evidence accepted for closeout: `44 passed, 4 warnings`; `ruff` passed; `git diff --check` passed.

### Implementation Plan

- Add a narrow `CodeIndexService` lifecycle module for OV data-dir path resolution, slug-plus-hash account/resource keys, layout creation, `build.lock` ownership, atomic metadata persistence, provider-compatible staging requests, and active promotion.
- Add a separate `ResourceSnapshotBuilder` boundary that materializes source only from `VikingFS`, filters generated/provider/internal/build-cache files, writes deterministic manifest JSON, and computes `source_fingerprint`.
- Export only the lifecycle foundation names from `openviking/codeint/__init__.py`; do not hook this story into `add_resource`, HTTP, CLI, Bot, MCP, stable query operations, warnings, wait, or stale semantics.
- Review continuation: harden snapshot URI canonical-child validation, ready metadata path/evidence validation, promotion rollback ordering, and terminal failed/incompatible provider metadata persistence with focused regression tests.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Implemented `CodeIndexService` with OV-managed `<ov-data-dir>/code_indexes/<account>/<resource>/` layout creation, deterministic safe keys, provider-compatible staging workspace shape, per-resource `build.lock`, metadata read/write, and active promotion.
- Implemented `ResourceSnapshotBuilder` using `VikingFS.ls(..., LS_ALL_NODES, show_all_hidden=True)` and `read_file_bytes(...)` to copy only filtered source bytes into staging workspaces and emit deterministic manifest/fingerprint data.
- Metadata writes now use temp-file/fsync best-effort/`os.replace`, and malformed/partial/identity-mismatched or evidence-light `ready` metadata falls back to safe `missing`.
- Tests cover layout/root resolution, Codegraph provider guard compatibility, snapshot filter/determinism/fingerprint behavior, metadata atomic/fallback behavior, lock contention, active promotion ordering, and external status redaction.
- Story boundaries preserved: no changes to `ResourceService.add_resource`, HTTP routes, CLI, MCP, Bot, failure warning UX, wait/stale semantics, or stable query surfaces.
- ✅ Resolved review finding [HIGH]: snapshot materialization now rejects listing entries whose `uri` escapes or redirects outside the exact canonical child of the current resource URI.
- ✅ Resolved review finding [HIGH]: ready metadata now validates managed active workspace and `active/workspace/.codegraph` index evidence on both write and read.
- ✅ Resolved review finding [HIGH]: promotion now writes building metadata before swapping active workspace, retains backup through ready metadata replacement, and rolls back active plus terminal failure metadata on promotion write errors.
- ✅ Resolved review finding [MEDIUM]: non-promotable failed/incompatible provider results now persist terminal metadata and clean staging without deleting the existing active workspace.
- Clean review closeout completed: independent reviewer approved Story 2.3 with no actionable findings; story and sprint status moved to `done`.

### File List

- `_bmad-output/implementation-artifacts/2-3-create-ov-managed-code-workspace-and-metadata.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-08-code-index-workspace-lifecycle.md`
- `openviking/codeint/__init__.py`
- `openviking/codeint/index_service.py`
- `openviking/codeint/snapshot.py`
- `tests/codeint/test_index_service.py`
- `tests/codeint/test_snapshot_builder.py`

### Change Log

- 2026-07-08: Created Story 2.3 with OV-managed workspace, source snapshot, metadata, lock, and atomic lifecycle foundation context; status `ready-for-dev`.
- 2026-07-08: Implemented Story 2.3 lifecycle foundation, snapshot materialization, atomic metadata, promotion primitives, tests, and memory log; status `review`.
- 2026-07-08: Addressed code review findings - 4 items resolved; status remains `review`.
- 2026-07-08: Clean review approval closeout recorded; status `done`.

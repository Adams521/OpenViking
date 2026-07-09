---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 2.2: Add Provider Probe And Build Adapter

Status: done

## Story

As an OpenViking maintainer,
I want a minimal Codegraph provider probe/build adapter in the index lifecycle,
so that lifecycle stories can classify incompatible providers and avoid false-ready indexes before stable query APIs exist.

## Acceptance Criteria

1. Given Codegraph is unavailable, schema-incompatible, missing required capabilities, or points outside the OV-managed workspace, when the lifecycle probe runs, then metadata records `incompatible` or `failed` with a structured sanitized reason and never records `ready`.
2. Given Codegraph probe, build, path mapping sanity check, JSON parsing, or metadata validation fails, when a build lifecycle completes, then `active/` is not promoted, terminal metadata is written, and resource import remains usable with warnings.
3. Given Story 2.2 is only the minimal provider adapter slice, when implementation is complete, then it defines `CodeIntelligenceProvider`/`CodegraphProvider` probe and build behavior without implementing `/api/v1/code-intelligence/*`, Bot tools, MCP tools, stable `ov code` CLI, or query-time stable service operations.
4. Given Codegraph CLI output may be non-JSON on errors even when a command supports `-j`, when the adapter consumes provider output, then it validates JSON parsing explicitly and normalizes non-JSON, not-found, uninitialized-directory, missing-binary, version mismatch, schema mismatch, capability mismatch, and build failure cases without relying on exit code alone.
5. Given provider-native details are implementation-specific, when provider output is parsed or errors are normalized, then that logic lives only in `openviking/codeint/providers/codegraph.py` or an equivalent provider adapter boundary and does not leak raw paths, raw stderr, stack traces, or provider-native JSON to upper service, HTTP, Bot, MCP, or stable CLI layers.
6. Given the adapter is allowed to build only OV-managed staging workspaces, when it runs Codegraph build commands, then it only invokes `codegraph init <workspace>` and/or `codegraph index <workspace>` for paths under the OV-managed staging workspace contract and does not hook itself into `add_resource` lifecycle in this story.

## Tasks / Subtasks

- [x] Add minimal provider package and contracts (AC: 1, 3, 5)
  - [x] Create `openviking/codeint/providers/` with `__init__.py`, `base.py`, and `codegraph.py`.
  - [x] Define a minimal `CodeIntelligenceProvider` protocol for this story with `probe(...)` and `build(...)` only, or isolate future query protocol expansion behind non-runtime placeholders.
  - [x] Add provider result models needed by this story, such as `ProviderProbe`, `ProviderBuildRequest`, `ProviderBuildResult`, and normalized provider error fields, using existing Pydantic V2/forbid-extra style where models are serialized or persisted.
  - [x] Export only stable provider boundary names from `openviking/codeint/providers/__init__.py` and avoid exporting Codegraph-native schemas.
- [x] Implement `CodegraphProvider.probe()` (AC: 1, 4, 5)
  - [x] Detect missing or non-executable `codegraph` binary and return terminal `incompatible`/`failed` metadata with a sanitized `CodeIndexLastError`.
  - [x] Check provider version; V1 local evidence is `codegraph` `1.2.0`, but implement a maintainable supported-version check instead of hard-coding raw command text across the codebase.
  - [x] Check required capabilities for the V1 matrix: `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`.
  - [x] Check extraction/schema version from JSON status/probe evidence when available; classify missing or unsupported schema as `incompatible` rather than `ready`.
  - [x] Validate the index path/workspace path is canonicalized under `<ov-data-dir>/code_indexes/<account>/<resource>/.../builds/<build_id>/workspace` or `active/workspace` before trusting provider status.
  - [x] Treat uninitialized directories, not-found symbols, malformed JSON, ANSI/text errors, and command failures as normalized provider errors; do not rely on `returncode == 0` as proof of valid JSON.
- [x] Implement build adapter for OV-managed staging workspace only (AC: 2, 3, 6)
  - [x] Accept a staging workspace path supplied by the lifecycle layer; do not discover or read the user's original checkout.
  - [x] Guard that the staging workspace is inside the OV-managed code-index root before invoking any provider command.
  - [x] Run `codegraph init <workspace>` for a fresh staging workspace; `init` builds the initial index in Codegraph `1.2.0`.
  - [x] Run `codegraph index <workspace>` only when the adapter needs a full rebuild of an already initialized staging workspace; do not use `sync`, `unlock`, `uninit`, `upgrade`, or raw native exec from product surfaces.
  - [x] After build, run a probe/status validation and minimal path-mapping sanity check before returning a promotable build result.
  - [x] Return terminal `failed` or `incompatible` metadata on any failed build/probe/validation path; do not promote `active/` in this story.
- [x] Keep lifecycle integration deliberately out of scope (AC: 2, 3, 6)
  - [x] Do not hook `ResourceService.add_resource`, `enqueue_git_add_resource`, watch refresh, or resource reindex to the new adapter.
  - [x] Do not implement `CodeIndexService`, stable `CodeIntelligenceService`, HTTP routes, CLI commands, MCP tools, Vikingbot tools, or query fallback behavior.
  - [x] Do not change existing `/api/v1/code/outline`, `/api/v1/code/search`, or `/api/v1/code/expand`.
- [x] Add fixture-driven provider tests (AC: 1, 2, 4, 5, 6)
  - [x] Add `tests/codeint/providers/` with fixtures for valid `status -j` output, valid build/status output, malformed JSON, ANSI/text errors, uninitialized directory output, not-found output, missing binary, unsupported version, unsupported schema, missing capability, outside-workspace path, and provider stderr containing absolute paths.
  - [x] Test that non-JSON provider output is rejected by JSON parse validation even if a fixture simulates exit code `0`.
  - [x] Test that normalized errors never include raw absolute paths, raw stderr, stack traces, or OV internal workspace paths.
  - [x] Test that build commands are invoked only for canonical OV-managed staging workspaces and never for user checkout paths.
  - [x] Test that failure paths produce `CodeIndexStatus.FAILED` or `CodeIndexStatus.INCOMPATIBLE`, never `READY`.
  - [x] Test that all provider-native parsing helpers remain in `openviking/codeint/providers/codegraph.py`.
- [x] Update story record only after implementation (AC: all)
  - [x] Record implementation commands and validation results in this story file.
  - [x] Update File List and Change Log.

### Review Follow-ups (AI)

- [x] [AI-Review][HIGH] Parse real Codegraph 1.2.0 `status -j` extraction version fields and support verified extraction version `24`.
- [x] [AI-Review][HIGH] Stop treating missing capability fields as full capability evidence; require explicit command capability probe when status lacks a reliable capability field.
- [x] [AI-Review][HIGH] Require explicit absolute workspace/index path evidence before returning `ready` or promotable build results.
- [x] [AI-Review][HIGH] Reject top-level Codegraph help as command capability evidence even when `codegraph <command> --help` exits `0`; require command-specific `Usage:` and JSON option evidence.
- [x] [AI-Review][HIGH] Require provider `indexPath` evidence under `workspace/.codegraph` only; do not accept sibling `workspace.parent/.codegraph` paths before `ready` or promotable build.

## Dev Notes

### Scope Boundary

- This story is the Epic 2 provider-adapter slice only.
- Implement provider probe/build primitives that later lifecycle stories can call.
- Do not implement stable query service/API or any user-facing Code Intelligence surface.
- Do not connect the adapter to `add_resource`; Story 2.4 owns that lifecycle hook.
- Do not expose raw native Codegraph execution; trusted native CLI belongs to Epic 4.
- Existing AST code APIs remain untouched.

### Current Code State From Story 2.1

- `openviking/codeint/models.py` already defines:
  - `CodeIntelligenceProviderName` with only `codegraph`;
  - `CodeIndexStatus` with `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `CodeIntelligenceConfig` with `extra="forbid"`;
  - `CodeIndexLastError`, `CodeIndexFallback`, `InternalCodeIndexMetadata`, and allowlist-based `ExternalCodeIndexStatus`.
- `openviking/codeint/__init__.py` exports the Story 2.1 model boundary.
- `ResourceService.add_resource(...)` and `enqueue_git_add_resource(...)` accept a separate optional `code_intelligence` argument, but Story 2.1 intentionally did not act on it.
- Existing model tests are in `tests/codeint/test_models.py`.
- Preserve Story 2.1's separation between semantic/vector `build_index` and Code Intelligence config; never reuse `build_index` for Codegraph enablement.
- The current worktree contains Story 2.1 product diffs and docs correction diffs. Work with those files as current state; do not revert or overwrite unrelated changes.

### Provider Contract Requirements

- `CodegraphProvider.probe()` must check:
  - binary/callable backend exists;
  - provider version is supported;
  - required capabilities are available;
  - extraction/schema version is supported or explicitly unavailable with a terminal incompatibility reason;
  - index/workspace path belongs to the OV-managed code-index workspace.
- `CodegraphProvider.build()` may call provider-native build commands only against OV-managed staging workspaces.
- Provider-native parsing, command result interpretation, version/schema compatibility, and error normalization must stay inside `openviking/codeint/providers/codegraph.py` or an equivalent adapter module.
- Upper layers should receive normalized models only: provider name/version/schema/capabilities/status and sanitized error summaries.
- Avoid broad abstractions beyond what probe/build needs. Story 3.1 expands the provider protocol for stable queries.

### Verified Local Codegraph CLI Evidence

- Local dependency review result: `codegraph` is installed on `PATH` with version `1.2.0`.
- Verified command help on 2026-07-08:
  - `codegraph init [path]` initializes CodeGraph in a project directory and builds the initial index.
  - `codegraph index [path]` rebuilds the full index from scratch, same result as fresh init.
  - `codegraph status [path] -j` supports JSON output.
  - `codegraph query <search> -p <path> -j`, `callers <symbol> -p <path> -j`, `callees <symbol> -p <path> -j`, and `impact <symbol> -p <path> -j` support JSON on successful paths.
- Dependency review warning: successful JSON-capable commands are not enough. Not-found, uninitialized directory, and other exceptional paths may produce text/ANSI/non-JSON output, including cases where future wrappers or provider behavior could report success-like status. Always parse JSON and treat parse failure as a normalized provider error.
- Do not include raw local path strings from command output in user-visible errors, persisted external status, or test assertion messages.

### Error Normalization Requirements

Normalize at least these provider failures:

| Failure case | Expected normalized handling |
| --- | --- |
| Binary missing or not executable | `incompatible` or `failed`; sanitized `provider_binary_missing` style code |
| Unsupported provider version | `incompatible`; include safe provider version if available |
| Unsupported/missing schema or extraction version | `incompatible`; no `ready` |
| Missing required capability | `incompatible`; list only safe capability names |
| Uninitialized staging workspace | `failed` or `incompatible`; sanitized summary |
| Non-JSON output from a `-j` command | `failed`; JSON parse failure summary without raw output |
| Not-found/native query output during sanity check | `failed`; no raw symbol/path/stderr leak |
| Provider stderr contains absolute path | sanitize before metadata/warnings |
| Index path outside OV-managed workspace | `incompatible`; no command execution beyond safe inspection |
| Build command exits non-zero | `failed`; terminal metadata, no promotion |

Use existing `CodeIndexLastError` for sanitized summaries unless implementation needs an internal provider-only error type that is converted before persistence.

### Workspace And Promotion Guardrails

- The V1 workspace contract is:

```text
<ov-data-dir>/code_indexes/<account_id>/<resource_id_or_hash>/
  active/
    workspace/
    .codegraph/
  builds/
  metadata.json
  build.lock
```

- This story may validate a staging workspace such as `builds/<build_id>/workspace`.
- Promotion of staging to `active/` belongs to lifecycle orchestration. The provider build result can say "promotable" only after probe, build, path-mapping sanity check, and metadata validation pass.
- If any check fails, the lifecycle must have enough normalized information to write terminal metadata and leave `active/` unchanged.

### Testing Requirements

- Prefer focused unit tests with fake command runners instead of invoking real Codegraph in normal test runs.
- Keep real CLI smoke tests optional or isolated; the normal suite should pass when Codegraph is not installed by using fixtures/mocks for missing-binary behavior.
- Suggested targets:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/providers
uv run ruff check openviking/codeint tests/codeint
git diff --check
```

- Include regression fixtures that prove non-JSON output is rejected after JSON parse validation, not accepted because the command path normally supports `-j`.

### Project Structure Notes

- Add provider code under `openviking/codeint/providers/`.
- Keep provider tests under `tests/codeint/providers/`.
- If new model types are reusable provider boundary DTOs, place them in `openviking/codeint/models.py` or a small provider-local module; avoid scattering provider-native result shapes across the service layer.
- Do not add `openviking/codeint/service.py`, `index_service.py`, `path_mapping.py`, or `openviking/server/routers/code_intelligence.py` unless absolutely necessary for probe/build tests. Those modules are primarily later-story surfaces.

### Previous Story Intelligence

- Story 2.1 established the model and config foundation and is `done`.
- Story 2.1 review follow-ups tightened:
  - direct use of global `get_task_tracker()` instead of a resource-service task tracker cache;
  - structured forbid-extra fallback DTOs;
  - existing HTTP 400 `INVALID_ARGUMENT` validation behavior;
  - enum instances in status model tests.
- Reuse these patterns rather than introducing ad hoc dictionaries or broad service changes.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 2.2]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Provider Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Required Epic 2 Implementation Contracts]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#3-provider-backend-and-v1-operation-scope]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#State machine, locking, and atomic metadata]
- [Source: _bmad-output/specs/spec-codegraph-integration/provider-adapter.md#Probe]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Workspace Materialization Contract]
- [Source: _bmad-output/specs/spec-codegraph-integration/implementation-plan.md#Phase 1: Index Lifecycle]
- [Source: _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md#Dev Notes]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Implementation Plan

- Add a minimal provider boundary under `openviking/codeint/providers/` with Pydantic V2 forbid-extra result DTOs and probe/build-only protocol.
- Keep Codegraph-native command execution, JSON parsing, compatibility checks, and error normalization inside `providers/codegraph.py`.
- Cover provider behavior with fake-runner, fixture-driven tests before wiring any lifecycle service.
- Review continuation: harden real Codegraph `status -j` parsing, command capability evidence, and explicit path evidence without entering Story 2.3 lifecycle work.
- Retry review continuation: tighten help-output capability proof and converge path readiness checks to Codegraph init's actual `workspace/.codegraph` location.

### Debug Log References

- `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-dev-story --key workflow`
- `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-create-story --key workflow`
- `cat _bmad-output/implementation-artifacts/sprint-status.yaml`
- `cat _bmad-output/planning-artifacts/epics.md`
- `cat _bmad-output/planning-artifacts/prd.md`
- `cat _bmad-output/planning-artifacts/architecture.md`
- `cat _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md`
- `cat docs/design/2026-07-08-codegraph-v1-contract-freeze.md`
- `cat _bmad-output/specs/spec-codegraph-integration/provider-adapter.md`
- `cat _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md`
- `cat _bmad-output/specs/spec-codegraph-integration/implementation-plan.md`
- `cat _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md`
- `mcp__codegraph.codegraph_explore(projectPath=<project-root>, query="OpenViking codeint CodeIntelligenceConfig InternalCodeIndexMetadata ResourceService add_resource code_intelligence current implementation")`
- `codegraph --version`
- `codegraph --help`
- `codegraph init --help`
- `codegraph index --help`
- `codegraph status --help`
- `codegraph query --help`
- `codegraph callers --help`
- `codegraph callees --help`
- `codegraph impact --help`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph.py` (red: failed because `openviking.codeint.providers` did not exist)
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph.py` (green: 13 passed, 4 warnings)
- `uv run ruff check --fix openviking/codeint tests/codeint/test_provider_codegraph.py`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py` (21 passed, 4 warnings)
- `uv run ruff check openviking/codeint tests/codeint/test_provider_codegraph.py` (passed)
- `git diff --check` (passed)
- `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` (passed)
- `codegraph definitely-not-a-command --help` (confirmed exit `0` with top-level help, not command-specific help)
- `codegraph query --help`, `codegraph status --help`, `codegraph callers --help`, `codegraph callees --help`, `codegraph impact --help` (confirmed command-specific `Usage: codegraph <command>` and `-j, --json`)
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph.py` (red: 3 failed after adding retry review regressions)
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph.py` (green: 20 passed, 4 warnings)
- `codegraph status . -j` (confirmed real Codegraph 1.2.0 status uses `index.builtWithExtractionVersion` / `index.currentExtractionVersion` value `24` and does not include `capabilities`)
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph.py` (red: 7 failed after adding review follow-up regression tests)
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_provider_codegraph.py` (green: 17 passed, 4 warnings)
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py` (25 passed, 4 warnings)
- `uv run ruff check openviking/codeint tests/codeint/test_provider_codegraph.py` (passed)
- `git diff --check` (passed)
- `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` (passed)
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py` (retry review validation: 28 passed, 4 warnings)
- `uv run ruff check openviking/codeint tests/codeint/test_provider_codegraph.py` (retry review validation: passed)
- `git diff --check` (retry review validation: passed)
- `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` (retry review validation: passed)

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to story creation and sprint tracking; no product code was modified by story creation.
- Implemented a minimal provider package with `CodeIntelligenceProvider`, `ProviderProbe`, `ProviderBuildRequest`, and `ProviderBuildResult`.
- Implemented `CodegraphProvider.probe()` and `build()` with OV-managed workspace guards, supported version/schema/capability checks, explicit JSON parsing, and sanitized terminal errors.
- Kept lifecycle, HTTP, CLI, MCP, Bot, query service, and `add_resource` integration out of scope.
- Added fake-runner fixture tests for missing binary, unsupported version/schema/capability, malformed/non-JSON output, uninitialized/not-found output, path escape, sanitized stderr, staging-only build, and happy path build/probe.
- Resolved review finding [HIGH]: real Codegraph 1.2.0 `status -j` extraction version is parsed from `index.builtWithExtractionVersion` / `index.currentExtractionVersion` and supports verified extraction version `24`.
- Resolved review finding [HIGH]: missing capability fields no longer imply full capability support; the adapter probes required command help or returns incompatible.
- Resolved review finding [HIGH]: probe/build readiness now requires explicit absolute workspace and index path evidence under the guarded OV-managed `.codegraph` location.
- Resolved review finding [HIGH]: command capability probing now rejects top-level help and requires command-specific `Usage: codegraph <command>` plus `-j`/`--json` evidence.
- Resolved review finding [HIGH]: provider readiness now accepts only `workspace/.codegraph` index path evidence. Older notes show a sibling `.codegraph` layout, but Story 2.2 is converged to Codegraph init's actual workspace-local index behavior per retry review.
- Clean review closeout: independent reviewer returned `Verdict: Approve` with no actionable findings; Story 2.2 marked `done`.

### File List

- `_bmad-output/implementation-artifacts/2-2-add-provider-probe-and-build-adapter.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `docs/agent-memory/log/2026-07-08-codegraph-provider-adapter.md`
- `docs/agent-memory/log/2026-07-08-codegraph-provider-review-followups.md`
- `docs/agent-memory/log/2026-07-08-codegraph-provider-retry-review.md`
- `openviking/codeint/providers/__init__.py`
- `openviking/codeint/providers/base.py`
- `openviking/codeint/providers/codegraph.py`
- `tests/codeint/test_provider_codegraph.py`
- `tests/codeint/providers/fixtures/ansi_error.txt`
- `tests/codeint/providers/fixtures/malformed_json.txt`
- `tests/codeint/providers/fixtures/missing_capability.json`
- `tests/codeint/providers/fixtures/missing_paths_status.json`
- `tests/codeint/providers/fixtures/not_found.txt`
- `tests/codeint/providers/fixtures/outside_workspace_status.json`
- `tests/codeint/providers/fixtures/real_status_1_2_0.json`
- `tests/codeint/providers/fixtures/relative_paths_status.json`
- `tests/codeint/providers/fixtures/sibling_index_status.json`
- `tests/codeint/providers/fixtures/uninitialized.txt`
- `tests/codeint/providers/fixtures/unsupported_schema.json`
- `tests/codeint/providers/fixtures/valid_status.json`

### Change Log

- 2026-07-08: Created Story 2.2 with provider probe/build adapter context and status `ready-for-dev`.
- 2026-07-08: Implemented Story 2.2 provider probe/build adapter and marked status `review`.
- 2026-07-08: Addressed code review findings - 3 HIGH items resolved; Story 2.2 remains `review`.
- 2026-07-08: Addressed retry code review findings - 2 HIGH items resolved; command help probing now requires command-specific JSON-capable help, and path readiness is converged to `workspace/.codegraph`; Story 2.2 remains `review`.
- 2026-07-08: Clean review closeout approved with no actionable findings; Story 2.2 marked `done`.

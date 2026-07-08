---
baseline_commit: 22131233a9c2587f7de78b2b3cd05e048bc01da2
---

# Story 1.1: Validate Codegraph Workspace Spike

Status: done

## Story

As an OpenViking maintainer,
I want evidence that Codegraph can run against an OV-managed workspace,
so that later stories do not build on an untested indexing model.

## Acceptance Criteria

1. Given a local C++ code resource candidate and an OV data-dir workspace location, when the spike evaluates Codegraph from an OV-managed workspace, then it records provider availability, version/schema evidence if available, build/reuse outcome, and definition/callers/callees query examples.
2. Given provider results include file paths, when the spike maps them back to resource-relative paths, then it records the mapping approach that worked and path shapes that must be filtered.
3. Given current OpenViking resource ingestion and API constraints, when the spike is complete, then it records implementation blockers and contract decisions needed before Epic 2.
4. Given the readiness gate is blocked for product implementation, when this story completes, then it updates planning artifacts only and does not modify production code paths.

## Tasks / Subtasks

- [x] Inspect current OpenViking resource ingestion and code API surfaces (AC: 3)
  - [x] Identify local directory upload/materialization constraints.
  - [x] Identify existing `/api/v1/code/*` route compatibility constraints.
  - [x] Identify current Bot/MCP readonly path validation constraints.
- [x] Inspect local Codegraph evidence and workspace assumptions (AC: 1, 2)
  - [x] Check whether Codegraph data or commands are available locally.
  - [x] Record what evidence exists for C++ symbols/calls/references.
  - [x] Record how workspace-relative paths can map to `viking://resources/...`.
- [x] Create a spike results artifact (AC: 1, 2, 3, 4)
  - [x] Write `docs/design/2026-07-08-codegraph-spike-results.md`.
  - [x] Include provider evidence, path mapping findings, blockers, and decisions needed.
  - [x] Include a recommendation for whether Epic 2 can start.
- [x] Validate the spike artifact and update this story (AC: 4)
  - [x] Confirm no production code was changed.
  - [x] Confirm the artifact contains no sensitive absolute local paths; only placeholder path shapes such as `/home/...` are used for redaction requirements.
  - [x] Update Dev Agent Record, File List, Change Log, and Status.

### Review Findings

- [x] [Review][Patch] OV-managed workspace evidence was missing — fixed by adding a disposable OV-controlled C++ workspace, running `codegraph init/status/query/callers/callees`, recording sanitized evidence, and deleting the generated `.codegraph` DB artifact.
- [x] [Review][Patch] Production-code change proof was too narrow — fixed by recording full dirty-worktree context and explicitly scoping Story 1.1-owned changes to artifact/design files only.
- [x] [Review][Patch] Path mapping only covered happy path — fixed by adding a path-shape evidence table and fail-closed requirements for untested failure shapes.
- [x] [Review][Patch] Recommendations could be misread as frozen decisions — fixed by marking Story 1.2 recommendations non-binding until readiness is updated to `ready-for-implementation`.
- [x] [Review][Patch] API namespace conflict could mislead implementation — fixed by stating that `/api/v1/code-intelligence/*` supersedes the original `/api/v1/code/*` examples for V1.
- [x] [Review][Patch] Secret/path scan scope was incomplete — fixed by scanning all Story 1.1-owned artifacts and distinguishing placeholder redaction strings from real absolute paths.

## Dev Notes

- Product implementation remains blocked by `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md`. This story is a spike/contract artifact only.
- The canonical spec is `_bmad-output/specs/spec-codegraph-integration/SPEC.md`; companions define lifecycle, API, path security, provider, bot, CLI, and risk contracts.
- Existing AST endpoints use `/api/v1/code/outline`, `/api/v1/code/search`, and `/api/v1/code/expand`; V1 code intelligence should avoid conflict by using `/api/v1/code-intelligence/*` unless later changed.
- The readiness review identified relevant current code surfaces:
  - `openviking/server/routers/resources.py` for `AddResourceRequest`.
  - `openviking/server/routers/code.py` for current AST code routes.
  - `openviking/service/resource_service.py` for resource add/watch/wait lifecycle.
  - `openviking/utils/resource_processor.py` for resource processing/materialization.
  - `bot/vikingbot/channels/access_policy.py` and `bot/vikingbot/agent/tools/ov_file.py` for readonly Bot constraints.
  - `openviking/server/mcp_endpoint.py` for current MCP URI validation.
- Do not implement `openviking/codeint` in this story. That belongs to Epic 2+ after contracts are frozen.

### Project Structure Notes

- Planning artifacts live under `_bmad-output/planning-artifacts/`.
- Story artifacts live under `_bmad-output/implementation-artifacts/`.
- Spike result docs should live under `docs/design/` because they refine the design basis and are useful to future implementers.

### References

- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md]
- [Source: docs/design/2026-07-08-codegraph-integration-design.md]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- Activation/config:
  - `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-dev-story --key workflow`
  - `sed -n '1,260p' _bmad/bmm/config.yaml`
  - `git rev-parse HEAD` -> `22131233a9c2587f7de78b2b3cd05e048bc01da2`
- Current OV surfaces inspected:
  - `openviking/server/routers/resources.py`
  - `openviking/server/routers/code.py`
  - `openviking/service/resource_service.py`
  - `openviking/utils/resource_processor.py`
  - `openviking/server/local_input_guard.py`
  - `bot/vikingbot/channels/access_policy.py`
  - `bot/vikingbot/agent/tools/ov_file.py`
  - `openviking/server/mcp_endpoint.py`
- Codegraph evidence:
  - `codegraph --version` -> `1.2.0`
  - `codegraph init _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace` -> `Indexed 1 files`; `6 nodes, 8 edges in 108ms`
  - `codegraph status -j _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace` -> initialized true; version 1.2.0; fileCount 1; nodeCount 6; edgeCount 8
  - `codegraph query -p _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace -j -l 10 BuildSpikeProjectionContext`
  - `codegraph callers -p _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace -j -l 10 BuildSpikeProjectionContext`
  - `codegraph callees -p _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace -j -l 10 BuildSpikeProjectionContext`
  - `codegraph status <xs-perception-source-checkout>` -> index up to date; 1517 files, 34912 nodes, 92876 edges.
  - `mcp__codegraph.codegraph_status(projectPath=<xs-perception-source-checkout>)` -> matching indexed file/node/edge evidence.
  - `sqlite3 <xs-perception-codegraph-db> '.tables'`
  - `sqlite3 <xs-perception-codegraph-db> "SELECT key, value FROM project_metadata ORDER BY key;"`
  - `sqlite3 <xs-perception-codegraph-db> "SELECT kind, COUNT(*) FROM edges GROUP BY kind ORDER BY COUNT(*) DESC;"`
  - `codegraph query -p <xs-perception-source-checkout> -j -l 5 BuildRoadHazardGroundProjectionContext`
  - `codegraph node -p <xs-perception-source-checkout> BuildRoadHazardGroundProjectionContext --limit 80`
  - `codegraph callers -p <xs-perception-source-checkout> -j -l 10 BuildRoadHazardGroundProjectionContext`
  - `codegraph callees -p <xs-perception-source-checkout> -j -l 10 BuildRoadHazardGroundProjectionContext`
- Workspace/path checks:
  - `find <ov-data-dir> -maxdepth 4 -type d -name '.codegraph' -print`
  - `find <ov-materialized-xs-perception> -path '*road_hazard_projection_utils.cpp' -print`
  - `diff -q <xs-perception-source-file> <ov-materialized-resource-file>`
  - `timeout 5s codegraph status <ov-materialized-xs-perception>` -> exit `124`, no output.
- Artifact validation:
  - `rg -n "/home|/tmp|sk-|token|secret|password|AKIA|BEGIN .*PRIVATE" docs/design/2026-07-08-codegraph-spike-results.md _bmad-output/implementation-artifacts/1-1-validate-codegraph-workspace-spike.md _bmad-output/implementation-artifacts/sprint-status.yaml` -> only placeholder/redaction-policy strings, no raw local absolute path or secret.
  - `git status --short -- _bmad-output/implementation-artifacts/1-1-validate-codegraph-workspace-spike.md _bmad-output/implementation-artifacts/sprint-status.yaml docs/design/2026-07-08-codegraph-spike-results.md`
  - `git diff --name-only 22131233a9c2587f7de78b2b3cd05e048bc01da2 --` -> full worktree includes pre-existing unrelated production/test changes outside Story 1.1; Story 1.1-owned modifications are the story, sprint status, spike doc, and disposable fixture under `_bmad-output/implementation-artifacts/codegraph-spike-workspace/`.
  - `git diff --check -- _bmad-output/implementation-artifacts/1-1-validate-codegraph-workspace-spike.md _bmad-output/implementation-artifacts/sprint-status.yaml docs/design/2026-07-08-codegraph-spike-results.md`

### Completion Notes List

- Created the spike/contract artifact at `docs/design/2026-07-08-codegraph-spike-results.md`.
- Recorded current OpenViking ingestion, `/api/v1/code/*`, Bot readonly, and MCP code-tool constraints without modifying production code.
- Recorded local Codegraph provider availability, schema/version evidence, indexed C++ counts, definition/callers/callees examples, references/calls counts, and OV path-mapping findings.
- Added disposable OV-controlled workspace evidence for `codegraph init/status/query/callers/callees`; this validates feasibility of a clean source snapshot, not the production lifecycle service.
- Confirmed product implementation remains blocked: Epic 2 should not start until Story 1.2 freezes workspace materialization, provider backend, API/config schema, state machine, redaction/security tests, and updates readiness status to `ready-for-implementation`.
- No production unit/integration tests were added because this story is documentation/spike-only and explicitly scoped to contract artifacts; validation used provider commands, read-only repository checks, redaction scans, and markdown/YAML checks.

### File List

- `_bmad-output/implementation-artifacts/1-1-validate-codegraph-workspace-spike.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `_bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace/src/spike_projection.cpp`
- `docs/design/2026-07-08-codegraph-spike-results.md`

### Change Log

- 2026-07-08: Added Codegraph workspace spike results artifact; updated Story 1.1 tasks, Dev Agent Record, File List, Change Log, and status to review; updated sprint status to review.
- 2026-07-08: Addressed code-review findings by adding disposable OV-controlled Codegraph workspace evidence, clarifying non-binding Story 1.2 recommendations, tightening path/redaction language, and moving status to done.

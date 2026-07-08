---
baseline_commit: 22131233a9c2587f7de78b2b3cd05e048bc01da2
---

# Story 1.2: Freeze V1 Integration Contracts

Status: done

## Story

As an OpenViking maintainer,
I want the remaining product and architecture decisions closed,
so that implementation stories have explicit acceptance criteria.

## Acceptance Criteria

1. Given the current spec open questions, when this story completes, then decisions exist for enablement naming, workspace materialization, native exec exposure, warning persistence, reindex command scope, stale behavior, and existing AST API compatibility.
2. Given the readiness blockers, when this story completes, then the planning artifacts state which blockers are resolved and which remain intentionally deferred.
3. Given Story 1.1 spike evidence and the Codegraph integration spec companions, when contracts are frozen, then implementation stories can depend on a single V1 contract artifact for provider backend, state machine, locking, atomic metadata, redaction test matrix, and fallback/logging behavior.
4. Given this is an Epic 1 contract-freeze story, when the work completes, then only BMad, planning, and docs artifacts are changed; no production code under `openviking/`, `bot/`, `openviking_cli/`, `crates/`, or `web-studio/` is modified by this story.

## Tasks / Subtasks

- [x] Load the required BMad workflow and planning context (AC: 1, 2, 3, 4)
  - [x] Read `.agents/skills/bmad-create-story/SKILL.md`.
  - [x] Read `.agents/skills/bmad-dev-story/SKILL.md`.
  - [x] Read `_bmad-output/planning-artifacts/epics.md`.
  - [x] Read `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md`.
  - [x] Read `docs/design/2026-07-08-codegraph-spike-results.md`.
  - [x] Read `_bmad-output/specs/spec-codegraph-integration/SPEC.md` and listed companion artifacts.
- [x] Freeze V1 integration contracts in a dedicated design artifact (AC: 1, 3)
  - [x] Decide provider-neutral enablement naming and validation scope.
  - [x] Decide OV-managed workspace materialization.
  - [x] Decide Codegraph provider backend.
  - [x] Decide native exec exposure boundaries.
  - [x] Decide warning persistence and fallback/logging contract.
  - [x] Decide reindex command scope and stale behavior.
  - [x] Preserve existing AST API compatibility.
  - [x] Define state machine, locking, atomic metadata, and redaction test matrix.
- [x] Update implementation readiness gate (AC: 2)
  - [x] Change readiness status to `ready-for-implementation`.
  - [x] Record resolved blockers.
  - [x] Record deferred but non-blocking items.
- [x] Validate story completion and update tracking (AC: 4)
  - [x] Update `_bmad-output/implementation-artifacts/sprint-status.yaml` for Story 1.2 to `done`.
  - [x] Confirm changed files are artifact/docs only.
  - [x] Run markdown/YAML/static validation commands and record results.

### Review Findings

- [x] [Review][Patch] Epic 2 gate opened at `review` — fixed by requiring Story 1.1 and Story 1.2 `done` before product-code implementation.
- [x] [Review][Patch] V1 listed unsupported `references`/`outline` operations — fixed by freezing the V1 operation matrix to `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`, and deferring Codegraph-backed `references`/`outline`.
- [x] [Review][Patch] Logging contract allowed absolute path leakage in internal logs — fixed by removing the normal log/telemetry exception and requiring sanitized summaries/resource-relative identifiers.
- [x] [Review][Patch] Story 1.2 AC4 evidence did not account for the dirty worktree — fixed by recording that unrelated production/test changes pre-existed this story and that Story 1.2-owned files are limited to BMad/docs artifacts.
- [x] [Review][Patch] Snapshot builder contract was under-specified — fixed by freezing `ResourceSnapshotBuilder`, source manifest, and manifest-derived `source_fingerprint`.
- [x] [Review][Patch] Internal metadata and external status schema were not separated — fixed by requiring an explicit external allowlist DTO and provider status redaction fixtures.
- [x] [Review][Patch] Trusted native exec boundary was under-specified — fixed by restricting V1 native exec to local-process/same-host and readonly Codegraph commands.
- [x] [Review][Patch] Stale/reindex triggers were under-specified — fixed by defining manifest fingerprint and lifecycle triggers that mark ready indexes stale before query fallback.
- [x] [Review][Patch] Canonical spec still contained open questions and stale companion wording — fixed by replacing open questions with resolved V1 decisions and aligning lifecycle/operational companions.
- [x] [Review][Patch] Spec companions were ignored by git — fixed by adding a targeted `.gitignore` exception for `_bmad-output/specs/spec-codegraph-integration/**`.

## Dev Notes

- Product implementation was blocked by `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md` until Story 1.2 froze the remaining contracts.
- Story 1.1 established provider availability and disposable OV-managed workspace evidence in `docs/design/2026-07-08-codegraph-spike-results.md`. It did not implement lifecycle production code and explicitly left Story 1.2 decisions non-binding until this story.
- Canonical spec context lives in `_bmad-output/specs/spec-codegraph-integration/SPEC.md` with companions for API, lifecycle, provider adapter, path security, bot routing, CLI, operations, implementation plan, and risk register.
- Existing AST endpoints remain `/api/v1/code/outline`, `/api/v1/code/search`, and `/api/v1/code/expand`; V1 Code Intelligence uses `/api/v1/code-intelligence/*`.
- Do not implement `openviking/codeint`, routers, CLI commands, Bot tools, MCP tools, or tests in this story. Those belong to Epic 2+ implementation stories.

### Contract Artifact Summary

- New frozen contract artifact: `docs/design/2026-07-08-codegraph-v1-contract-freeze.md`.
- The artifact supersedes prior non-binding recommendations in the integration design and spike notes for V1 implementation purposes.
- Frozen decisions cover enablement naming, workspace materialization, provider backend, native exec exposure, warning persistence, reindex command scope, stale behavior, AST API compatibility, state machine, locking, atomic metadata, redaction tests, fallback, and logging.

### Project Structure Notes

- Planning artifacts live under `_bmad-output/planning-artifacts/`.
- Story artifacts live under `_bmad-output/implementation-artifacts/`.
- Design artifacts live under `docs/design/`.
- Project memory logs live under `docs/agent-memory/log/` and are docs artifacts, not production code.

### References

- [Source: _bmad-output/planning-artifacts/epics.md]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md]
- [Source: _bmad-output/specs/spec-codegraph-integration/provider-adapter.md]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md]
- [Source: docs/design/2026-07-08-codegraph-spike-results.md]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- Activation/config:
  - `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-create-story --key workflow` -> workflow resolved; no activation prepend/append steps; persistent fact glob had no `project-context.md` matches.
  - `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-dev-story --key workflow` -> workflow resolved; no activation prepend/append steps; persistent fact glob had no `project-context.md` matches.
  - `sed -n '1,240p' _bmad/bmm/config.yaml` -> communication/document language 中文; implementation artifacts under `_bmad-output/implementation-artifacts`.
  - `git rev-parse HEAD` -> `22131233a9c2587f7de78b2b3cd05e048bc01da2`.
- Required context loaded:
  - `.agents/skills/bmad-create-story/SKILL.md`
  - `.agents/skills/bmad-dev-story/SKILL.md`
  - `_bmad-output/planning-artifacts/epics.md`
  - `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md`
  - `docs/design/2026-07-08-codegraph-spike-results.md`
  - `_bmad-output/specs/spec-codegraph-integration/SPEC.md`
  - `_bmad-output/specs/spec-codegraph-integration/api-contract.md`
  - `_bmad-output/specs/spec-codegraph-integration/architecture-decisions.md`
  - `_bmad-output/specs/spec-codegraph-integration/bot-routing.md`
  - `_bmad-output/specs/spec-codegraph-integration/cli-contract.md`
  - `_bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md`
  - `_bmad-output/specs/spec-codegraph-integration/implementation-plan.md`
  - `_bmad-output/specs/spec-codegraph-integration/operational-contract.md`
  - `_bmad-output/specs/spec-codegraph-integration/path-security-budget.md`
  - `_bmad-output/specs/spec-codegraph-integration/provider-adapter.md`
  - `_bmad-output/specs/spec-codegraph-integration/risk-register.md`
  - `_bmad-output/specs/spec-codegraph-integration/.memlog.md`
  - `_bmad-output/implementation-artifacts/1-1-validate-codegraph-workspace-spike.md`
  - `_bmad-output/planning-artifacts/prd.md`
  - `_bmad-output/planning-artifacts/architecture.md`
  - `docs/design/2026-07-08-codegraph-integration-design.md`

### Completion Notes List

- Created the Story 1.2 implementation artifact and moved it directly to `review` because the work is docs/contract-only and self-validated.
- Created `docs/design/2026-07-08-codegraph-v1-contract-freeze.md` as the V1 frozen contract artifact.
- Updated readiness from `blocked-for-product-implementation` to `ready-for-implementation`; all original blocking issues are now resolved by explicit V1 decisions or moved to deferred non-blocking work.
- Updated PRD, architecture, epics, and spec companions to align with the final V1 operation matrix and reviewed safety contracts.
- Updated sprint tracking so `1-2-freeze-v1-integration-contracts` is `done` and `epic-1` is `done`.
- Added an agent-memory log for future agents.
- Addressed code-review and adversarial-review findings by tightening the operation matrix, snapshot contract, external status boundary, native exec boundary, stale triggers, logging redaction, canonical spec wording, spec tracking, and Epic 2 gate.
- No production code was modified by this story.

### Validation Commands / Results

- `python3 -c "import yaml; yaml.safe_load(open('_bmad-output/implementation-artifacts/sprint-status.yaml')); print('yaml ok')"` -> `yaml ok`.
- `rg -n "^## (Acceptance Criteria|Tasks / Subtasks|Dev Agent Record)|^### File List|^### Change Log|Validation Commands / Results|No production code" _bmad-output/implementation-artifacts/1-2-freeze-v1-integration-contracts.md` -> required story sections found.
- `rg -n "status: ready-for-implementation|Resolved Blockers|Deferred But Non-Blocking|Epic 2 product-code implementation may start" _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md` -> readiness status, resolved blockers, deferred non-blockers, and Epic 2 gate found.
- `rg -n "1-2-freeze-v1-integration-contracts: done|epic-1: done" _bmad-output/implementation-artifacts/sprint-status.yaml` -> Story 1.2 and Epic 1 status are `done`.
- `rg -n "code_intelligence\\.enabled|OV data-dir owned clean source snapshot|Codegraph CLI JSON|trusted local CLI|stale 状态不返回 stale code evidence|/api/v1/code-intelligence|Redaction test matrix|Fallback and logging contract" docs/design/2026-07-08-codegraph-v1-contract-freeze.md` -> required frozen contract topics found.
- `codegraph impact -p _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace -j BuildSpikeProjectionContext` after disposable fixture init -> JSON output with `nodeCount=2`, `edgeCount=1`, and affected symbols; generated `.codegraph` DB removed after validation.
- `rg -n '(/home/adams/proj|/home/adams/code|BEGIN .*PRIVATE|AKIA|sk-[A-Za-z0-9_-]{20,})' docs/design/2026-07-08-codegraph-v1-contract-freeze.md _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md docs/agent-memory/log/2026-07-08-codegraph-v1-contract-freeze.md` -> no matches; no real repo-local absolute path or secret pattern in non-story deliverables.
- Story file note: the story contains command text for validation traceability; no credential, token, private key, or production code content was added.
- `rg -n "[[:blank:]]$" docs/design/2026-07-08-codegraph-v1-contract-freeze.md _bmad-output/implementation-artifacts/1-2-freeze-v1-integration-contracts.md _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md _bmad-output/implementation-artifacts/sprint-status.yaml docs/agent-memory/log/2026-07-08-codegraph-v1-contract-freeze.md` -> no matches.
- `git status --short -- .gitignore _bmad-output/implementation-artifacts/1-2-freeze-v1-integration-contracts.md _bmad-output/implementation-artifacts/sprint-status.yaml _bmad-output/planning-artifacts/prd.md _bmad-output/planning-artifacts/architecture.md _bmad-output/planning-artifacts/epics.md _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md _bmad-output/specs/spec-codegraph-integration docs/design/2026-07-08-codegraph-v1-contract-freeze.md docs/agent-memory/index.md docs/agent-memory/log/2026-07-08-codegraph-v1-contract-freeze.md` -> target files are docs/BMad artifacts plus `.gitignore` tracking exception only; no Story 1.2-owned production path is listed.
- `git status --short` -> worktree includes unrelated pre-existing production/test changes under `bot/`, `openviking/`, `openviking_cli/`, `tests/`, and `uv.lock`; Story 1.2 did not edit those paths and its owned file list is limited to this story's BMad/docs artifacts plus the targeted `.gitignore` tracking exception.
- `git check-ignore -v _bmad-output/specs/spec-codegraph-integration/SPEC.md || true` -> targeted unignore rule applies, so canonical spec artifacts are commit-eligible.

### File List

- `_bmad-output/implementation-artifacts/1-2-freeze-v1-integration-contracts.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `_bmad-output/planning-artifacts/prd.md`
- `_bmad-output/planning-artifacts/architecture.md`
- `_bmad-output/planning-artifacts/epics.md`
- `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md`
- `_bmad-output/specs/spec-codegraph-integration/.memlog.md`
- `_bmad-output/specs/spec-codegraph-integration/SPEC.md`
- `_bmad-output/specs/spec-codegraph-integration/architecture-decisions.md`
- `_bmad-output/specs/spec-codegraph-integration/api-contract.md`
- `_bmad-output/specs/spec-codegraph-integration/bot-routing.md`
- `_bmad-output/specs/spec-codegraph-integration/cli-contract.md`
- `_bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md`
- `_bmad-output/specs/spec-codegraph-integration/implementation-plan.md`
- `_bmad-output/specs/spec-codegraph-integration/operational-contract.md`
- `_bmad-output/specs/spec-codegraph-integration/path-security-budget.md`
- `_bmad-output/specs/spec-codegraph-integration/provider-adapter.md`
- `_bmad-output/specs/spec-codegraph-integration/risk-register.md`
- `docs/design/2026-07-08-codegraph-v1-contract-freeze.md`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-08-codegraph-v1-contract-freeze.md`
- `.gitignore`

### Change Log

- 2026-07-08: Created Story 1.2 contract-freeze story artifact; added V1 contract-freeze design artifact; updated readiness gate and sprint tracking; recorded docs-only validation results.
- 2026-07-08: Addressed review findings; narrowed V1 operation scope, tightened redaction/native-exec/snapshot/stale contracts, updated Story 1.2 and Epic 1 status to done.
- 2026-07-08: Addressed final review findings; aligned canonical spec/companions and added a targeted `.gitignore` exception so BMad spec artifacts are trackable.

---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 2.1: Add Code Index Models And Configuration

Status: done

## Story

As an OpenViking administrator,
I want code intelligence configuration and status models,
so that code indexing can be enabled and inspected without ad hoc fields.

## Acceptance Criteria

1. Given config/request schemas use forbid-extra validation, when code intelligence fields are added, then valid fields parse and invalid provider/options are rejected with clear validation errors.
2. Given code index metadata is persisted, when status is read, then it supports `missing`, `building`, `ready`, `stale`, `failed`, and `incompatible`.
3. Given V1 uses provider-neutral naming, when HTTP `AddResourceRequest` or service-facing options include code intelligence configuration, then the public field is `code_intelligence` and `provider=codegraph` is the only accepted provider.
4. Given `ResourceService.add_resource(..., build_index=True)` already means vector/semantic indexing, when code intelligence config is added, then the existing `build_index` behavior and parameter name remain unchanged.
5. Given status metadata may contain internal paths in later stories, when this story exposes external status DTOs, then external models are allowlist-based and do not include workspace or index paths.

## Tasks / Subtasks

- [x] Add stable code intelligence model package (AC: 1, 2, 3, 5)
  - [x] Create `openviking/codeint/` with `models.py` and package exports.
  - [x] Define `CodeIntelligenceProviderName` limited to `codegraph`.
  - [x] Define `CodeIndexStatus` with `missing`, `building`, `ready`, `stale`, `failed`, and `incompatible`.
  - [x] Define forbid-extra enablement/config model with `enabled`, `provider`, `build_on_add_resource`, and `wait`.
  - [x] Define internal metadata and external status DTOs with separate field sets.
- [x] Wire configuration without changing existing semantic indexing (AC: 1, 3, 4)
  - [x] Add `code_intelligence` to `AddResourceRequest`.
  - [x] Add service-facing optional code intelligence parameter names without reusing `build_index`.
  - [x] Add global config model under `OpenVikingConfig` only if needed by this story's parsing contract.
- [x] Add focused tests for validation and status models (AC: 1, 2, 3, 4, 5)
  - [x] Test valid and invalid HTTP request payloads.
  - [x] Test config/model forbid-extra behavior and unsupported provider rejection.
  - [x] Test every status enum value round-trips.
  - [x] Test external status serialization excludes internal path fields.
- [x] Update BMAD/story tracking and memory docs (AC: all)
  - [x] Record validation commands and implementation notes.
  - [x] Update File List and Change Log.
- [x] Review Follow-ups (AI)
  - [x] [AI-Review][HIGH] Remove `ResourceService` task tracker caching and RuntimeError fallback; use `get_task_tracker()` directly.
  - [x] [AI-Review][MEDIUM] Replace arbitrary external status fallback dict with a forbid-extra structured fallback DTO and cover path-field leak rejection.
  - [x] [AI-Review][MEDIUM] Remove `code_intelligence` HTTP 422 validation special-case and restore existing HTTP 400 `INVALID_ARGUMENT` validation contract.
  - [x] [AI-Review][LOW] Pass `CodeIndexStatus` enum instances directly in model tests instead of `status.value`.

## Dev Notes

### Current Contract

- V1 public enablement field is provider-neutral:

```json
{
  "code_intelligence": {
    "enabled": true,
    "provider": "codegraph",
    "build_on_add_resource": true,
    "wait": true
  }
}
```

- `codegraph=true` must not be added as a public field.
- `provider` defaults to `codegraph`; V1 supports no other provider.
- Unknown nested `code_intelligence` fields must fail validation.
- `ResourceService.add_resource(..., build_index=True)` keeps its existing vector/semantic indexing meaning.
- This story defines models and request/config parsing only. Workspace creation, provider execution, add-resource build hooks, warning persistence behavior, and stale transitions are later Epic 2 stories.

### Existing Code Surfaces

- HTTP resource request model: `openviking/server/routers/resources.py::AddResourceRequest`.
- Resource service add-resource reserved argument list: `openviking/service/resource_service.py::_ADD_RESOURCE_ARGS_RESERVED_FIELDS`.
- Local client add-resource pass-through: `openviking/client/local.py::LocalClient.add_resource`.
- Client interface: `openviking_cli/client/base.py::BaseClient.add_resource`.
- Global config model: `openviking_cli/utils/config/open_viking_config.py::OpenVikingConfig`.
- Existing config unknown-field tests: `tests/test_config_loader.py`.
- Existing resource API tests: `tests/server/test_api_resources.py`.

### Implementation Guidance

- Add a new `openviking/codeint` boundary now, even if it is initially model-only. Later stories will place lifecycle, service, provider, path mapping, and API code under this package.
- Use Pydantic V2 style models already used in the repo. If using `ConfigDict(extra="forbid")`, keep error behavior consistent with `AddResourceRequest`.
- Keep external DTOs allowlist-based. `InternalCodeIndexMetadata` may include fields like `workspace_path` or `index_path` for later stories, but `ExternalCodeIndexStatus` must not expose those fields.
- Use literal/enum types that serialize predictably in JSON tests.
- Do not add Codegraph CLI execution in this story.
- Do not add `/api/v1/code-intelligence/*` routes in this story; that belongs to Epic 3.

### Testing Requirements

- Prefer focused tests:
  - `tests/codeint/test_models.py` for status/config/metadata DTO behavior.
  - `tests/server/test_api_resources.py` for request schema validation and pass-through.
  - `tests/test_config_loader.py` if global config parsing is changed.
- Minimum validation before review:

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py
uv run ruff check openviking/codeint openviking/server/routers/resources.py openviking/service/resource_service.py tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py
```

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 2.1]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#1-enablement-naming]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#5-warning-persistence]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Request Fields]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Required Epic 2 Implementation Contracts]

## Dev Agent Record

### Agent Model Used

GPT-5.5

### Debug Log References

- `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-create-story --key workflow`
- `sed -n '120,260p' _bmad-output/planning-artifacts/epics.md`
- `sed -n '1,260p' docs/design/2026-07-08-codegraph-v1-contract-freeze.md`
- `sed -n '1,150p' openviking/server/routers/resources.py`
- `sed -n '1,260p' openviking/service/resource_service.py`
- `sed -n '1,180p' openviking_cli/utils/config/open_viking_config.py`
- `python3 _bmad/scripts/resolve_customization.py --skill .agents/skills/bmad-dev-story --key workflow`
- `cat _bmad-output/implementation-artifacts/sprint-status.yaml`
- `cat _bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py`
- `uv run ruff check openviking/codeint openviking/server/app.py openviking/server/routers/resources.py openviking/service/resource_service.py openviking_cli/utils/config/open_viking_config.py tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py`
- `git diff --check`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/server/test_api_resources.py::test_add_resource_rejects_invalid_code_intelligence_payload tests/server/test_api_resources.py::test_add_resource_rejects_unknown_code_intelligence_field`
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py`
- `uv run ruff check openviking/codeint openviking/server/routers/resources.py openviking/service/resource_service.py openviking_cli/utils/config/open_viking_config.py tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py`
- `uv run ruff check openviking/server/app.py`
- `git diff --check`

### Implementation Plan

- Add a model-only `openviking.codeint` package with provider enum, index status enum, forbid-extra enablement config, internal metadata, and allowlist external status DTO.
- Wire HTTP and service parsing through an explicit `code_intelligence` parameter while preserving `build_index` for existing semantic/vector indexing.
- Add global `OpenVikingConfig.code_intelligence` parsing and focused tests for model validation, HTTP validation/pass-through, config validation, and external status redaction.
- Review-continuation fixes: keep TaskTracker ownership in the global service singleton, constrain fallback serialization with a forbid-extra DTO, restore existing HTTP validation status behavior, and remove status-string coercion from tests.

### Completion Notes List

- Created story context from Epic 2 Story 2.1 and V1 contract-freeze artifacts.
- Added stable Code Intelligence V1 models and exports under `openviking/codeint`.
- Added `code_intelligence` parsing to HTTP add-resource and service add-resource surfaces; `build_index` remains unchanged and `args.code_intelligence` is rejected as a reserved field.
- Added `OpenVikingConfig.code_intelligence` with forbid-extra nested validation.
- Restored existing HTTP 400 `INVALID_ARGUMENT` validation contract for `code_intelligence` request schema errors.
- Added regression coverage for model defaults/statuses, unsupported provider/unknown fields, HTTP pass-through, config parsing, external status redaction, and service parameter separation.
- Validation passed: targeted pytest, ruff check, and `git diff --check`.
- Resolved review finding [HIGH]: Removed `ResourceService` `_task_tracker` cache and `_get_task_tracker()` fallback; all resource service task tracking calls now use `get_task_tracker()` directly.
- Resolved review finding [MEDIUM]: Added forbid-extra `CodeIndexFallback` DTO and regression tests that reject `workspace_path` and `index_path` in fallback payloads.
- Resolved review finding [MEDIUM]: Removed the `code_intelligence` HTTP 422 special-case from `openviking/server/app.py`; API tests now assert HTTP 400 with `INVALID_ARGUMENT`.
- Resolved review finding [LOW]: Changed code index status round-trip test to pass `CodeIndexStatus` enum instances directly.
- Review-continuation validation passed: targeted pytest, requested pytest suite, requested ruff checks, app.py ruff check, and `git diff --check`.
- Senior Developer Review (AI)复审结果为 Approve；所有 Review Follow-ups 已勾选并保持完成状态，Story 2.1 收尾状态更新为 `done`。

### File List

- `_bmad-output/implementation-artifacts/2-1-add-code-index-models-and-configuration.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-08-code-intelligence-models-config.md`
- `openviking/codeint/__init__.py`
- `openviking/codeint/models.py`
- `openviking/server/app.py`
- `openviking/server/routers/resources.py`
- `openviking/service/resource_service.py`
- `openviking_cli/utils/config/open_viking_config.py`
- `tests/codeint/test_models.py`
- `tests/server/test_api_resources.py`
- `tests/test_config_loader.py`

### Change Log

- 2026-07-08: Created Story 2.1 with implementation context and status `ready-for-dev`.
- 2026-07-08: Implemented Story 2.1 Code Intelligence models/configuration, added tests and validation evidence, and moved status to `review`.
- 2026-07-08: Addressed Changes Requested review follow-ups for tracker ownership, structured fallback DTO, HTTP validation status, and enum test typing; status remains `review`.
- 2026-07-08: Recorded Senior Developer Review (AI) Approve outcome and moved Story 2.1 to `done`.

## Senior Developer Review (AI)

### Review Date

2026-07-08

### Review Outcome

Approve

### Summary

- Story 2.1 implementation and review-continuation fixes are approved.
- Code intelligence models/configuration, HTTP/config validation, service parameter separation, and external status redaction meet the acceptance criteria.
- All Review Follow-ups (AI) are checked and resolved.

### Verification Evidence

- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py` → passed (`77 passed, 4 warnings`).
- `uv run ruff check openviking/codeint openviking/server/routers/resources.py openviking/service/resource_service.py openviking_cli/utils/config/open_viking_config.py tests/codeint/test_models.py tests/server/test_api_resources.py tests/test_config_loader.py` → passed.
- `uv run ruff check openviking/server/app.py` → passed.
- `python3 -c "import yaml; yaml.safe_load(open('_bmad-output/implementation-artifacts/sprint-status.yaml')); print('yaml ok')"` → passed (`yaml ok`).
- `git diff --check` → passed.

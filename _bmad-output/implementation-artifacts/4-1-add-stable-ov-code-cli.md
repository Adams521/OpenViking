---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 4.1: Add Stable ov code CLI

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为本地 OpenViking 用户，
我希望通过稳定的 `ov code ...` 命令查看 code intelligence status 和符号证据，
以便在 CLI 中消费与 HTTP/MCP/Bot 相同的 provider-neutral、脱敏、可降级 Code Intelligence V1 合同，而不接触 Codegraph-native 输出。

## Acceptance Criteria

1. Given OpenViking Rust CLI is the `ov` entrypoint, when Story 4.1 is implemented, then it adds exactly one stable top-level command group `ov code` with V1 subcommands `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`.
2. Given a resource URI, when `ov code status <resource_uri>` runs, then it calls the existing `/api/v1/code-intelligence/status` stable status contract and prints provider-neutral status fields, fallback metadata, and safe warnings when present.
3. Given a resource URI and required query fields, when `ov code symbols|definition|callers|callees|impact` runs, then it calls the matching `/api/v1/code-intelligence/*` endpoint through the existing Rust HTTP client and never calls Codegraph CLI, reads `.codegraph`, parses provider JSON, starts builds, waits for builds, or mutates code index metadata.
4. Given `--output json` is used, when any `ov code` subcommand succeeds, then the CLI emits machine-readable JSON using the existing CLI output conventions and preserves the stable service result shape, including `status`, `provider`, `resource_uri`, `index_status`, `nodes`, `edges`, `fallback`, `warnings`, `filtered_count`, and `provider_metadata` when present.
5. Given table output is used, when code evidence is available, then the CLI prints concise user-safe evidence using only safe fields from the service DTO: `name`, `qualified_name`, `kind`, `uri`, `relative_path`, line range, bounded `snippet`, and graph edge summaries. It must not print `internal_path`, `workspace_path`, `index_path`, raw stdout/stderr, command tuples, `.codegraph`, temp upload paths, source checkout paths, or unmapped provider paths.
6. Given code intelligence is unavailable or a provider query fails, when the HTTP API returns a handled `status=fallback` result or non-ready status metadata, then the CLI treats the command as a handled response, prints a short user-safe fallback warning, preserves JSON fallback fields, and does not fail with provider internals or stack traces.
7. Given command input is missing or invalid, when Clap or the server validation rejects it, then the CLI returns the existing structured CLI error behavior without adding provider-specific fallback logic. Required fields are enforced: `symbols --query`, `definition|callers|callees|impact --symbol`; numeric limits/depth are bounded to the HTTP contract.
8. Given Story 4.1 is stable CLI scope only, when implementation is complete, then it does not implement trusted native `ov codegraph workspace|exec`, MCP tools, Vikingbot tools/router, Bot `qa_readonly` allowlist changes, telemetry/admin status, reindex/stale lifecycle changes, provider compatibility regression suite, Codegraph-backed `references`, or Codegraph-backed `outline`.
9. Given existing CLI, HTTP, service, path safety, and fallback contracts already exist, when tests run, then targeted Rust CLI parsing/client/rendering tests pass, existing Code Intelligence HTTP/service tests remain compatible, and `git diff --check` passes.

## Tasks / Subtasks

- [x] Add stable `ov code` command shape in the Rust CLI (AC: 1, 7, 8)
  - [x] Add a `CodeCommands` subcommand enum in `crates/ov_cli/src/main.rs` with `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`.
  - [x] Add `Commands::Code { action: CodeCommands }` as a normal server-backed command group.
  - [x] Use positional `resource_uri` for every subcommand.
  - [x] Use `--query` for `symbols`; use `--symbol` for `definition`, `callers`, `callees`, and `impact`.
  - [x] Add optional `--kind`, `--limit`, `--depth`, and `--no-snippets` only where supported by the HTTP request DTOs.
  - [x] Do not add `references`, `outline`, `reindex`, `workspace`, `exec`, `native`, or provider-specific stable CLI commands in this story.
- [x] Wire `ov code` to existing HTTP Code Intelligence V1 endpoints (AC: 2, 3, 4, 6)
  - [x] Add narrow `HttpClient` helper methods in `crates/ov_cli/src/client.rs` for `/api/v1/code-intelligence/status`, `/symbols`, `/definition`, `/callers`, `/callees`, and `/impact`.
  - [x] Reuse existing `get`/`post` and request-body compaction patterns; do not add a new HTTP stack or dependency.
  - [x] For `status`, prefer the existing `GET /api/v1/code-intelligence/status?resource_uri=...` or the existing `POST /status` endpoint consistently; both are already supported by Story 3.4.
  - [x] For operation endpoints, send only strict request fields accepted by the HTTP DTOs: `resource_uri`, `query` or `symbol`, optional `kind`, optional `limit`, optional `depth`, and `include_snippets`.
  - [x] Treat HTTP 2xx operation responses with inner `status=fallback` as successful handled CLI responses; invalid request/server errors still use normal CLI error handling.
- [x] Add output rendering for stable code results (AC: 4, 5, 6)
  - [x] Create `crates/ov_cli/src/commands/code.rs` and export it from `crates/ov_cli/src/commands/mod.rs`.
  - [x] For JSON, reuse `output_success` and the current CLI JSON behavior; do not hand-roll a second incompatible envelope.
  - [x] For table output, render status/fallback/warnings and evidence rows from safe DTO fields only.
  - [x] Print fallback warnings from `warnings` to stderr or a clearly labeled table section, but never print raw provider details.
  - [x] Keep output bounded by the service DTO; do not rehydrate snippets by reading local files.
- [x] Preserve CLI infrastructure behavior (AC: 1, 7, 8)
  - [x] Add `code` to pre-parse config gating so `ov code ...` requires `ovcli.conf` like other server-backed commands.
  - [x] Add `code` to plain-help/group handling where needed so `ov code help` points users to `ov code --help`.
  - [x] Keep `--sudo` unsupported for `ov code`; it is a user data-plane command, not an admin/system/reindex command.
  - [x] Keep Python `openviking_cli/rust_cli.py` unchanged unless a packaging smoke test proves the wrapper needs no-op awareness. The Python wrapper should continue only to exec the Rust `ov` binary, except `doctor`.
- [x] Add focused tests (AC: 1, 4, 5, 6, 7, 8, 9)
  - [x] Add Rust parser tests for every `ov code` subcommand, required field behavior, `--output json`, `--limit`, `--depth`, and `--no-snippets`.
  - [x] Add pre-parse config gate tests for `ov code`, `ov code status`, and incomplete known `ov code` commands.
  - [x] Add rendering tests proving table output includes fallback warnings and safe evidence fields but excludes forbidden markers such as `internal_path`, `workspace_path`, `.codegraph`, `/home/`, `/tmp/openviking-upload`, `stderr`, and `stdout`.
  - [x] Add client/body construction tests or command module unit tests proving each subcommand targets the correct `/api/v1/code-intelligence/*` endpoint and sends no null/unknown fields.
  - [x] Run existing service/API regressions when practical to prove the CLI did not require server contract changes.
- [x] Preserve story records only after implementation/review (AC: 9)
  - [x] Update this story's Dev Agent Record, File List, Change Log, and sprint tracking only after product implementation and review.
  - [x] Do not modify completed Story 2.x / 3.x history artifacts as part of Story 4.1 implementation.

## Dev Notes

### Scope Boundary

- Story 4.1 owns only the stable `ov code ...` CLI surface that consumes existing Code Intelligence V1 service/HTTP contracts.
- In scope:
  - Rust CLI command parsing and dispatch for stable code operations;
  - Rust HTTP client helpers for existing `/api/v1/code-intelligence/*` endpoints;
  - CLI JSON/table output using safe service DTO fields;
  - handled fallback display;
  - focused CLI tests and compatibility checks.
- Out of scope:
  - trusted native `ov codegraph workspace|exec` (Story 4.2);
  - MCP readonly code tools (Story 4.3);
  - Vikingbot code tools/router and `qa_readonly` allowlist (Story 4.4);
  - telemetry/admin status, reindex/stale lifecycle, provider compatibility suite (Epic 5);
  - Codegraph-backed `references` and `outline`;
  - provider adapter parsing, HTTP route changes, service fallback semantics, and code index lifecycle changes.

### Stable CLI Contract For This Story

Command examples:

```bash
ov code status viking://resources/xs-perception
ov code symbols viking://resources/xs-perception --query RoadHazard --limit 10
ov code definition viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext
ov code callers viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext --limit 10 --depth 2
ov code callees viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext --limit 10 --depth 2
ov code impact viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext --limit 20 --depth 2
ov --output json code callers viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext
```

Suggested flag mapping:

- Common:
  - `resource_uri`: positional, passed as `resource_uri`;
  - `--kind <kind>`: optional for operations whose HTTP DTO accepts `kind`;
  - `--limit <n>`: optional, bounded by the HTTP DTO and Clap value parser where practical;
  - `--no-snippets`: maps to `include_snippets=false`; absence maps to `include_snippets=true`.
- `symbols`:
  - required `--query <text>`;
  - optional `--kind`, `--limit`, `--no-snippets`.
- `definition`:
  - required `--symbol <name>`;
  - optional `--kind`, `--limit`, `--no-snippets`.
- `callers` / `callees` / `impact`:
  - required `--symbol <name>`;
  - optional `--kind`, `--limit`, `--depth`, `--no-snippets`.

Do not add client-side features that imply lifecycle control, such as `--wait`, `--build`, `--reindex`, `--refresh`, `--workspace`, or `--exec`.

### Current Code Intelligence State From Epic 2 And Epic 3

- `openviking/codeint/models.py` defines the strict provider-neutral lifecycle/status models and external allowlist DTOs:
  - `CodeIndexStatus`: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`;
  - `ExternalCodeIndexStatus` exposes safe status, fallback, warnings, timestamps, provider/version/schema/capabilities, and filtered count;
  - internal paths may exist in `InternalCodeIndexMetadata`, but external status must not expose them.
- `openviking/codeint/index_service.py` is the workspace/readiness authority. `read_query_readiness(...)` is read-only and never starts provider work, snapshot materialization, build, rebuild, or wait loops.
- `openviking/codeint/service.py` defines the stable service operation contract:
  - `CodeOperation`: `symbols`, `definition`, `callers`, `callees`, `impact`;
  - `CodeOperationResult.status`: `ok`, `fallback`, legacy `not_ready`, and `error`;
  - ready operations call exactly one provider method through the service;
  - non-ready statuses return `status=fallback`, empty evidence, safe fallback reason, and warnings;
  - provider query failures return `provider_query_failed` fallback except `provider_not_found`, which remains `ok` with empty results.
- `openviking/codeint/path_mapping.py` enforces strict `viking://resources/...` resource URIs, path mapping to safe resource-relative evidence, and budgets:
  - snippets max 120 lines;
  - callers/callees max 30 nodes;
  - impact max 50 nodes;
  - serialized result max 30,000 characters.
- `openviking/server/routers/code_intelligence.py` already exposes:
  - `GET /api/v1/code-intelligence/status`;
  - `POST /api/v1/code-intelligence/status`;
  - `POST /api/v1/code-intelligence/symbols`;
  - `POST /api/v1/code-intelligence/definition`;
  - `POST /api/v1/code-intelligence/callers`;
  - `POST /api/v1/code-intelligence/callees`;
  - `POST /api/v1/code-intelligence/impact`.
- The HTTP router already validates strict resource URI, unknown request fields, required operation fields, limit/depth bounds, and safe serialization. Story 4.1 should consume this contract rather than duplicate its business logic.

### Current CLI Files To Touch

- `crates/ov_cli/src/main.rs`
  - Current state: owns the Clap `Cli` and `Commands` enums, global hidden `--output table|json`, global `--compact`, identity flags, `supports_sudo`, pre-parse config gating, plain-help routing, command dispatch, and many parser unit tests.
  - Story change: add `CodeCommands`, `Commands::Code`, dispatch to `commands::code`, config-gate/help handling, and parser tests.
  - Preserve: existing command aliases, upload-option restrictions, `--sudo` support list, first-run language/config gates, and existing server-backed command behavior.
- `crates/ov_cli/src/client.rs`
  - Current state: wraps `BaseClient` with high-level endpoint helpers and uses `get`/`post`/`post_with_query`; `BaseClient` unwraps the server `result` envelope for typed responses and preserves `profile` for `serde_json::Value`.
  - Story change: add narrow Code Intelligence methods returning `serde_json::Value`.
  - Preserve: existing envelope unwrap behavior, `compact_request_body(...)` compatibility behavior, auth headers, profile query handling, and no new HTTP client stack.
- `crates/ov_cli/src/commands/mod.rs`
  - Current state: exports command modules.
  - Story change: add `pub mod code;`.
- `crates/ov_cli/src/commands/code.rs`
  - Current state: does not exist.
  - Story change: create this module for stable code command execution and safe output rendering.
- Avoid touching `crates/ov_cli/src/output.rs` unless the code renderer demonstrably needs a reusable helper. Prefer a local renderer in `commands/code.rs` to keep the diff small.
- Avoid touching `openviking_cli/rust_cli.py`; `pyproject.toml` already maps `ov` and `openviking` to this Python wrapper, which execs the packaged Rust binary.

### Implementation Guardrails

- Use existing Rust dependencies only: `clap`, `reqwest`, `serde`, `serde_json`, `tokio`, and local CLI modules. Do not add dependencies.
- Keep stable CLI bound to OpenViking HTTP/service contracts. The Rust CLI must not import or call Python `openviking.codeint.*` modules.
- Do not shell out to `codegraph`.
- Do not expose local workspace paths through stable `ov code`; trusted local workspace exposure belongs only to Story 4.2 `ov codegraph workspace`.
- Do not add fallback tool names such as MCP/Bot tools to the stable CLI DTO. Display the service fallback mode/reason and safe warnings.
- Do not transform `status=fallback` into a process failure. A handled fallback from the API is a successful CLI command with warning content.
- Do not read local source files to enrich snippets. Service output already enforces path safety and budgets.
- If using `serde_json::Value` for output, filter or render only known safe fields in table mode. JSON mode may emit the complete service-safe DTO returned by HTTP.
- Keep invalid request behavior separate from fallback behavior. Invalid CLI syntax or server `INVALID_ARGUMENT` remains an error.

### Previous Story Intelligence

- Epic 2 completed lifecycle and metadata foundation:
  - code intelligence configuration is provider-neutral and forbid-extra;
  - indexes live under OV-managed data-dir workspaces;
  - resource import remains usable when Codegraph fails;
  - query-readiness never builds;
  - stale and terminal statuses return safe fallback/readiness metadata.
- Story 3.1 isolated all Codegraph-native command execution and JSON parsing inside `openviking/codeint/providers/codegraph.py`.
- Story 3.2 introduced `CodeIntelligenceService` and locked no-provider-call behavior for non-ready statuses.
- Story 3.3 enforced service-level `viking://resources/...` URI mapping, path redaction, snippet/call-chain/impact/result budgets, and provider metadata filtering.
- Story 3.4 added `/api/v1/code-intelligence/*` HTTP endpoints and kept existing AST `/api/v1/code/outline|search|expand` compatible.
- Story 3.5 completed the operation-level fallback contract: non-ready and provider query failure responses are handled as `status=fallback` with safe warnings and no raw provider internals.

### Architecture And Contract Requirements

- Stable `ov code ...` commands consume `CodeIntelligenceService` via HTTP, not Codegraph and not internal workspace files.
- Query paths may use only `ready` indexes and must never build, rebuild, wait for, refresh, or mark stale.
- Stable operation set is exactly `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`.
- Codegraph-backed `references` and `outline` are deferred from V1. Existing AST `/api/v1/code/outline|search|expand` remains separate compatibility surface.
- External/stable CLI output must contain only user-safe resource URIs, relative paths, line numbers, bounded snippets, normalized metadata, safe fallback, and safe warnings.
- Absolute source paths, temp upload paths, OV data-dir paths, `.codegraph`, provider stdout/stderr, command tuples, and stack traces must be absent from stable CLI output.
- Native Codegraph execution remains trusted-local only and not part of this story.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- The current working tree contains many uncommitted Epic 2 and Epic 3 code intelligence artifacts. Treat current files as source of truth and do not revert unrelated modifications.
- Recent implementation patterns emphasize readonly/resource boundaries, path redaction, lock/readiness correctness, targeted tests, and small scoped diffs.

### Latest Technical Information

- No new package, SDK, framework, external API, or service dependency is required.
- The repository currently declares `clap = "4.5"`, `reqwest = "0.12"`, `serde = "1.0"`, `serde_json = "1.0"`, and `tokio = "1.38"` for `ov_cli`.
- Official Clap documentation reviewed through Context7 on 2026-07-09 confirms current Clap 4 derive patterns for subcommands, nested subcommands, enum value parsing, `Parser::parse_from` tests, and bool flag handling through `ArgAction`.
- Use existing project patterns around `#[derive(Parser)]`, `#[derive(Subcommand)]`, `#[derive(Args)]`, `ArgAction::Set`, and parser unit tests in `crates/ov_cli/src/main.rs`.

### Testing Requirements

Minimum focused validation after implementation:

```bash
cargo test -p ov_cli code
cargo test -p ov_cli cli_parses_code
cargo test -p ov_cli pre_parse_config_gate
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py
git diff --check
```

If command rendering/client helper changes are not covered by the filtered cargo tests, run the full Rust CLI crate tests:

```bash
cargo test -p ov_cli
```

If any server route, service, path mapper, lifecycle, MCP, Bot, or native Codegraph surface is touched unexpectedly, stop and re-scope before continuing; those surfaces are not Story 4.1.

Known broader-suite caveats from completed Epic 3:

- Full `uv run pytest -q -p no:cacheprovider -o addopts=''` was previously blocked during collection by unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title`.
- Full suite excluding `tests/oc2ov_test` was previously blocked by unrelated missing optional dependencies `psutil` and `google.genai`.

### Project Structure Notes

- Keep stable CLI code under `crates/ov_cli/src/`.
- Keep command-specific rendering in `crates/ov_cli/src/commands/code.rs`.
- Keep provider/service/path safety implementation under `openviking/codeint/` unchanged for this story.
- Keep HTTP API under `openviking/server/routers/code_intelligence.py` unchanged for this story.
- No `project-context.md` persistent facts were present in the repository during story creation.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 4.1]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#CLI Contract]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/cli-contract.md#Stable Commands]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Endpoint Namespace]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Request Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Path Mapping]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Failure Behavior]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#4-native-exec-exposure]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Redaction test matrix]
- [Source: _bmad-output/implementation-artifacts/3-2-implement-stable-code-operations.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-3-enforce-path-mapping-redaction-and-budgets.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-4-add-code-intelligence-http-api.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/3-5-implement-fallback-contract.md#Dev Notes]
- [Source: openviking/server/routers/code_intelligence.py]
- [Source: openviking/codeint/service.py]
- [Source: openviking/codeint/path_mapping.py]
- [Source: openviking/codeint/models.py]
- [Source: crates/ov_cli/src/main.rs]
- [Source: crates/ov_cli/src/client.rs]
- [Source: crates/ov_cli/src/base_client.rs]
- [Source: crates/ov_cli/src/output.rs]
- [Source: crates/ov_cli/src/commands/mod.rs]
- [Source: Context7 /clap-rs/clap docs reviewed 2026-07-09]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- Red phase: `cargo test -p ov_cli code` initially failed because `CodeCommands`, `commands::code::render_code_result_for_table`, and `HttpClient::code_*` helpers were not implemented.
- Validation: `cargo test -p ov_cli code` -> 6 passed.
- Validation: `cargo test -p ov_cli cli_parses_code` -> 2 passed.
- Validation: `cargo test -p ov_cli pre_parse_config_gate` -> 5 passed.
- Validation: `cargo test -p ov_cli` -> 393 passed.
- Validation: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` -> 122 passed, 4 existing Pydantic deprecation warnings.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 4.1 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context uses current repository implementation and completed Epic 2 / Epic 3 artifacts as source-of-truth context.
- Implemented stable Rust CLI `ov code` group with exactly `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`; required fields and bounded numeric options are enforced through Clap and existing server validation.
- Wired all code commands through the existing OpenViking HTTP `/api/v1/code-intelligence/*` contract using narrow `HttpClient` helpers and compact request bodies; no Codegraph CLI, `.codegraph`, provider-native parsing, build/wait/reindex, or lifecycle metadata mutation was added.
- Added command-specific JSON/table output behavior: JSON reuses `output_success`; table output renders status, fallback, warnings, safe node evidence, and edge summaries from service-safe DTO fields only.
- Added focused Rust parser, pre-parse gate, HTTP endpoint/body, rendering, help, and `--sudo` boundary tests; existing Python Code Intelligence API/service/path tests remained compatible.
- Clean BMAD Senior Developer Review (AI) closeout recorded with Verdict `Approve`, Total Issues `0`; no Story 4.2/4.3/4.4 or Epic 5 scope crossing was identified, and no product or test code was changed during closeout.

### File List

- `_bmad-output/implementation-artifacts/4-1-add-stable-ov-code-cli.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `crates/ov_cli/src/main.rs`
- `crates/ov_cli/src/client.rs`
- `crates/ov_cli/src/commands/mod.rs`
- `crates/ov_cli/src/commands/code.rs`
- `crates/ov_cli/src/help_ui.rs`
- `docs/agent-memory/log/2026-07-09-stable-ov-code-cli.md`

### Change Log

- 2026-07-09: Created Story 4.1 with stable `ov code` CLI scope, HTTP/service/fallback guardrails, strict Epic 4 boundary exclusions, current Rust CLI file guidance, and status `ready-for-dev`.
- 2026-07-09: Implemented stable `ov code` CLI over existing Code Intelligence V1 HTTP endpoints, added safe table rendering/JSON pass-through, focused Rust tests, help integration, and story/sprint status update to `review`.
- 2026-07-09: Closed out clean BMAD Senior Developer Review (AI) approval for Story 4.1 with Verdict `Approve`, Total Issues `0`, and moved Story 4.1 tracking to `done`.

## Senior Developer Review (AI)

### Review Date

2026-07-09

### Review Outcome

Approve

### Summary

- Story 4.1 clean review completed with Verdict `Approve` and Total Issues `0`.
- Review closeout confirmed stable `ov code` CLI scope only.
- No Story 4.2/4.3/4.4 or Epic 5 scope crossing was identified; no product or test code was changed during closeout.

### Verification Evidence

- `cargo test -p ov_cli code` -> passed (`6 passed`).
- `cargo test -p ov_cli cli_parses_code` -> passed (`2 passed`).
- `cargo test -p ov_cli pre_parse_config_gate` -> passed (`5 passed`).
- `cargo test -p ov_cli` -> passed (`393 passed`).
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` -> passed (`122 passed`, 4 existing Pydantic deprecation warnings).
- `cargo fmt --check --package ov_cli` -> passed.
- `cargo check -p ov_cli --message-format=short` -> passed.
- `git diff --check` -> passed.

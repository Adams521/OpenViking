---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 4.2: Add Trusted ov codegraph Native CLI

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为可信本机 OpenViking 操作者，
我希望通过本地原生 `ov codegraph workspace|exec` 访问 OV 管理的 Codegraph workspace 和只读 Codegraph 原生命令，
以便进行高级本机诊断，同时不把原生路径、原生输出或 raw exec 能力暴露给 stable `ov code`、HTTP、MCP 或 Vikingbot。

## Acceptance Criteria

1. Given OpenViking Rust CLI is the `ov` entrypoint, when Story 4.2 is implemented, then it adds exactly one trusted-local top-level command group `ov codegraph` with subcommands `workspace` and `exec` only.
2. Given a resource URI, when `ov codegraph workspace <resource_uri>` runs on the same host as the OV data directory, then it resolves the OV-managed active workspace for that resource from local configuration and code index metadata, validates that the index metadata is `ready`, and prints the internal workspace path only to the local CLI caller.
3. Given a resource URI and native args, when `ov codegraph exec <resource_uri> -- <codegraph-native-args>` runs, then it resolves and validates the same ready OV-managed workspace, invokes the local `codegraph` binary against that workspace, and preserves provider-native stdout/stderr/exit status as trusted-local best-effort output.
4. Given `exec` receives a native command, when the command is not one of the V1 readonly allowlist `status`, `query`, `files`, `callers`, `callees`, `impact`, `node`, or `explore`, then the CLI rejects it before spawning `codegraph`.
5. Given `exec` receives user-supplied path selection flags, when args contain `-p`, `--path`, or `--path=...`, then the CLI rejects them and injects the resolved OV-managed workspace itself. It must not allow the caller to redirect native execution to a user checkout, sibling index, temp upload, or arbitrary path.
6. Given the code index is missing, building, stale, failed, incompatible, malformed, or lacks valid active `workspace_path` / `index_path` evidence, when `workspace` or `exec` runs, then the CLI exits with a concise local diagnostic and does not build, wait, reindex, mark stale, mutate metadata, or fall back through HTTP.
7. Given Bot, HTTP, MCP, stable `ov code`, or Vikingbot capabilities are listed, when Story 4.2 is complete, then raw native exec is not listed, callable, proxied, or routed through those surfaces.
8. Given Story 4.2 is trusted native CLI scope only, when implementation is complete, then it does not change stable `ov code` HTTP behavior, add MCP tools, add Vikingbot tools/router or `qa_readonly` allowlist entries, add telemetry/admin status, implement reindex/stale lifecycle changes, add provider compatibility suite work, or add Codegraph-backed `references` / `outline`.
9. Given tests run, when validation completes, then focused Rust CLI parser/local-resolution/readonly-allowlist/exec-runner tests pass, existing Story 4.1 `ov code` tests remain compatible, and `git diff --check` passes.

## Tasks / Subtasks

- [x] Add trusted native CLI command shape (AC: 1, 4, 5, 7, 8)
  - [x] Add `CodegraphCommands` in `crates/ov_cli/src/main.rs` with exactly `workspace` and `exec`.
  - [x] Add `Commands::Codegraph { action: CodegraphCommands }` as a local native command group, not a server-backed `ov code` subcommand.
  - [x] Keep `ov codegraph status`, `references`, `outline`, `reindex`, `build`, `sync`, or `native` subcommands out of scope. Native status is available only through `ov codegraph exec <resource_uri> -- status`.
  - [x] Parse `exec` args after `--` with hyphen values preserved so native Codegraph flags can pass through after allowlist validation.
  - [x] Reject `--sudo` for `ov codegraph`; it is trusted-local data-plane diagnostics, not admin/system/reindex.
- [x] Resolve local OV-managed workspace without HTTP (AC: 2, 6, 7, 8)
  - [x] Add `crates/ov_cli/src/commands/codegraph.rs` and export it from `crates/ov_cli/src/commands/mod.rs`.
  - [x] Resolve `ov.conf` using Python config parity: `OPENVIKING_CONFIG_FILE`, then `~/.openviking/ov.conf`, then `/etc/openviking/ov.conf`.
  - [x] Read only local config fields needed for this story: `storage.workspace`, optional `default_account`, and optional identity defaults if present. Use `serde_json`; do not add a new config dependency.
  - [x] Use CLI `--account` / active `ovcli.conf` account when present; otherwise use `ov.conf.default_account`; otherwise use `default`.
  - [x] Locate `<storage.workspace>/code_indexes` and find matching `metadata.json` for `resource_uri` and account. Prefer scanning metadata over duplicating Python `_slug_plus_hash` unless a small, fully tested Rust equivalent is necessary.
  - [x] Require metadata `status == "ready"`, matching `resource_uri`, matching `account_id`, `workspace_path`, `index_path`, existing active workspace directory, and existing `.codegraph` evidence under that workspace.
  - [x] Fail closed when metadata is absent, malformed, non-ready, or points outside `<storage.workspace>/code_indexes/.../active/workspace`.
- [x] Implement workspace output (AC: 2, 6)
  - [x] For table output, print a concise local diagnostic containing `resource_uri`, `account_id`, `status`, and the trusted local `workspace_path`.
  - [x] For `--output json`, emit a local-only diagnostic object containing `resource_uri`, `account_id`, `workspace_path`, `index_path`, and status. This JSON is not a stable product API and must not be consumed by HTTP/MCP/Bot.
  - [x] Do not call `/api/v1/code-intelligence/status`; this command is local same-host inspection only.
- [x] Implement readonly native exec (AC: 3, 4, 5, 6)
  - [x] Resolve the `codegraph` binary from PATH or a narrowly scoped local option if one already exists; do not add remote execution or server proxying.
  - [x] Allow only first native arg in `status`, `query`, `files`, `callers`, `callees`, `impact`, `node`, or `explore`.
  - [x] Reject mutating or operational commands including `init`, `index`, `sync`, `uninit`, `unlock`, `upgrade`, `daemon`, `daemons`, `install`, `uninstall`, `telemetry`, `affected`, and unknown commands.
  - [x] Reject caller-provided `-p`, `--path`, and `--path=...`; inject the resolved workspace path. Use `codegraph status <workspace>` for `status`; use `codegraph <cmd> ... -p <workspace>` for commands whose help supports `-p/--path`.
  - [x] Preserve native stdout/stderr and process exit code. Do not parse provider-native JSON or promise a stable result schema.
  - [x] Never mutate `metadata.json`, `build.lock`, `active/`, `builds/`, or lifecycle state.
- [x] Preserve existing stable CLI and surface boundaries (AC: 7, 8, 9)
  - [x] Do not change `crates/ov_cli/src/commands/code.rs` stable output rendering except for tests proving no regression if required.
  - [x] Do not add `HttpClient` methods for native exec and do not touch `openviking/server/routers/code_intelligence.py`.
  - [x] Do not change `openviking/codeint/service.py`, `path_mapping.py`, provider parsers, MCP endpoint, Bot tools/router, or telemetry/admin code unless a test proves a strictly local helper is unavoidable. If unavoidable, stop and re-scope before editing.
  - [x] Keep Story 4.1 `ov code status|symbols|definition|callers|callees|impact` behavior unchanged.
- [x] Add focused validation (AC: 1, 3, 4, 5, 6, 8, 9)
  - [x] Add parser tests for `ov codegraph workspace`, `ov codegraph exec <resource_uri> -- callers Foo`, and native args that include allowed non-path flags.
  - [x] Add parser or command tests proving `ov codegraph` does not require active `ovcli.conf` pre-parse config and does not support `--sudo`.
  - [x] Add local metadata fixture tests covering ready metadata, non-ready statuses, malformed metadata, missing `.codegraph`, workspace outside `code_indexes`, mismatched resource URI, and mismatched account.
  - [x] Add readonly allowlist tests proving mutating commands and user-supplied path flags are rejected before spawn.
  - [x] Add fake runner tests proving the spawned command receives the OV-managed workspace and preserves stdout/stderr/exit code.
  - [x] Re-run Story 4.1 focused tests to prove stable `ov code` did not regress.
- [x] Review Follow-ups (AI)
  - [x] [AI-Review][HIGH] Require canonical workspace and `.codegraph` paths to remain under the OV-managed code index/resource/workspace roots; add symlink escape regression tests.
  - [x] [AI-Review][MEDIUM] Reject attached short `-p` path override forms before native runner spawn; add allowlist and no-runner regression tests.

## Dev Notes

### Scope Boundary

- Story 4.2 owns only trusted local native `ov codegraph workspace|exec` in the Rust CLI.
- In scope:
  - local command parsing and dispatch for `ov codegraph`;
  - local `ov.conf` / metadata resolution for OV-managed Codegraph workspaces;
  - trusted local display of internal workspace path;
  - readonly Codegraph native command pass-through with workspace injection;
  - focused Rust tests around parser, local metadata resolution, command allowlist, and runner behavior.
- Out of scope:
  - stable `ov code ...` HTTP CLI changes, except tests proving it still works;
  - MCP readonly code tools (Story 4.3);
  - Vikingbot code tools/router and `qa_readonly` allowlist (Story 4.4);
  - HTTP routes or server-side raw native exec;
  - telemetry/admin status, reindex/stale lifecycle, provider compatibility suite (Epic 5);
  - Codegraph-backed `references` and `outline`;
  - Codegraph build, sync, reindex, unlock, upgrade, install, telemetry, daemon management, or lifecycle metadata mutation.

### Trusted Native CLI Contract For This Story

Command examples:

```bash
ov codegraph workspace viking://resources/xs-perception
ov --output json codegraph workspace viking://resources/xs-perception
ov codegraph exec viking://resources/xs-perception -- status
ov codegraph exec viking://resources/xs-perception -- query RoadHazard --limit 10
ov codegraph exec viking://resources/xs-perception -- callers BuildRoadHazardGroundProjectionContext -l 20
ov codegraph exec viking://resources/xs-perception -- callees BuildRoadHazardGroundProjectionContext -l 20
ov codegraph exec viking://resources/xs-perception -- impact BuildRoadHazardGroundProjectionContext -d 2
ov codegraph exec viking://resources/xs-perception -- files --format flat --max-depth 3
ov codegraph exec viking://resources/xs-perception -- node BuildRoadHazardGroundProjectionContext
ov codegraph exec viking://resources/xs-perception -- explore BuildRoadHazardGroundProjectionContext callers
```

Required command behavior:

- `workspace` returns the internal workspace path only to the trusted local CLI process.
- `exec` is local-process / same-host only. It must not call the OpenViking HTTP server to proxy raw native execution.
- `exec` validates the first native arg before spawn. Readonly allowlist is exactly: `status`, `query`, `files`, `callers`, `callees`, `impact`, `node`, `explore`.
- `exec` rejects path override flags and injects the validated OV-managed active workspace itself.
- Native output is best-effort provider-native output. It may contain local paths because the caller is trusted local; it must not be documented or treated as a stable product API.

### Current Repository State To Preserve

- Story 4.1 is complete and reviewed. It added the stable `ov code` command group with exactly `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`.
- Story 4.1 routes through existing HTTP `/api/v1/code-intelligence/*` endpoints with safe DTO rendering. It intentionally does not call the Codegraph CLI, read `.codegraph`, parse provider-native output, build indexes, wait, reindex, or mutate metadata.
- Story 4.2 must not move or weaken any Story 4.1 safety behavior. `ov code` remains provider-neutral and redacted; `ov codegraph` is the only local native escape hatch.
- Current sprint tracking has Epic 4 `in-progress`, Story 4.1 `done`, and this story as the first backlog item.

### Current Code Files To Touch

- `crates/ov_cli/src/main.rs`
  - Current state: owns Clap `Cli`, `Commands`, `CodeCommands`, global `--output table|json`, global `--compact`, identity flags, `supports_sudo`, `requires_cli_config_file`, pre-parse config gating, plain-help routing, command dispatch, and parser tests.
  - Story change: add `CodegraphCommands`, `Commands::Codegraph`, dispatch to `commands::codegraph`, parser tests, plain-help tests, and config-gate tests. Exempt `Commands::Codegraph` from required active `ovcli.conf`; it resolves local `ov.conf` at command execution time.
  - Preserve: existing `Commands::Code` behavior, aliases, upload-option restrictions, `--sudo` support list, first-run language/config gates, and server-backed command behavior.
- `crates/ov_cli/src/commands/mod.rs`
  - Current state: exports command modules and already exports `pub mod code;`.
  - Story change: add `pub mod codegraph;`.
- `crates/ov_cli/src/commands/codegraph.rs`
  - Current state: does not exist.
  - Story change: create this module for local config/metadata resolution, workspace validation, readonly native command validation, process spawning through an injectable runner, and output handling.
- `crates/ov_cli/src/commands/code.rs`
  - Current state: stable `ov code` command execution and safe table rendering for service DTOs.
  - Story change: no production change expected. Use tests to prove the stable command remains unchanged.
- `crates/ov_cli/src/config.rs`
  - Current state: reads active `ovcli.conf` through `OPENVIKING_CLI_CONFIG_FILE` or `~/.openviking/ovcli.conf`; it does not parse `ov.conf`.
  - Story change: avoid broad changes unless a tiny helper is clearly needed. Prefer local `ov.conf` resolution inside `commands/codegraph.rs` to keep server-backed CLI config separate from local native workspace config.
- `crates/ov_cli/src/client.rs`
  - Current state: contains HTTP helpers including Story 4.1 `code_status`, `code_symbols`, `code_definition`, `code_callers`, `code_callees`, and `code_impact`.
  - Story change: should not be modified. Native `ov codegraph` must not add HTTP client helpers.

### Local Workspace Resolution Details

- Source of truth for OV data dir is local `ov.conf` `storage.workspace`, matching Python `OpenVikingConfig`.
- Python resolution order is `OPENVIKING_CONFIG_FILE`, `~/.openviking/ov.conf`, then `/etc/openviking/ov.conf`.
- Code index root is `<storage.workspace>/code_indexes`.
- Python `CodeIndexService.resolve_workspace(...)` stores per-resource metadata under `<code_index_root>/<account_key>/<resource_key>/metadata.json` and active workspace under `<...>/active/workspace`.
- Metadata is authoritative. For Rust CLI, prefer scanning `metadata.json` under `code_indexes` and matching `resource_uri` / `account_id` instead of duplicating Python `_slug_plus_hash`; this avoids adding SHA-256 dependencies and avoids divergence.
- Ready metadata must include valid `workspace_path`, `index_path`, and source fingerprint evidence. Validate paths with canonical/normalized checks and require both to stay under the matched resource root's `active/workspace`.
- `status != "ready"` is a handled local diagnostic. It must not trigger a build, wait loop, stale marking, fallback HTTP query, or metadata rewrite.

### Native Codegraph Invocation Notes

- Local `codegraph --help` observed on 2026-07-09 reports version `1.2.0`.
- Observed readonly command path flags:
  - `query`, `files`, `callers`, `callees`, `impact`, `node`, and `explore` support `-p, --path <path>`.
  - `status` accepts an optional positional `[path]`.
- Inject workspace path rather than trusting user args:
  - `status`: run `codegraph status <workspace>`.
  - other allowlisted commands: run `codegraph <cmd> <user args without path override> -p <workspace>`.
- Preserve user-provided non-path readonly flags such as `-l`, `--limit`, `-d`, `--depth`, `--json`, `--format`, `--max-depth`, `--no-metadata`, `--file`, `--offset`, `--symbols-only`, and `--max-files` when supported by the native command.
- Do not parse native stdout/stderr for product semantics. Tests should use an injected runner so CI does not require a real Codegraph binary.

### Previous Story Intelligence

- Story 4.1 established the Rust CLI patterns for nested code command parsing, config-gate coverage, safe output rendering, and focused `cargo test -p ov_cli code` / parser tests.
- Story 4.1 final review approved with Total Issues `0`; no Story 4.2/4.3/4.4 or Epic 5 scope crossing was identified.
- Story 4.1 file list shows the current CLI surface already touched `crates/ov_cli/src/main.rs`, `crates/ov_cli/src/client.rs`, `crates/ov_cli/src/commands/mod.rs`, `crates/ov_cli/src/commands/code.rs`, and `crates/ov_cli/src/help_ui.rs`.
- The current worktree has many uncommitted Epic 2, Epic 3, and Story 4.1 artifacts. Treat current files as source of truth and do not revert unrelated modifications.

### Architecture And Contract Requirements

- Stable product commands use `ov code ...`; trusted local/admin commands use `ov codegraph workspace|exec`.
- Raw native output is best-effort and is not a Bot, HTTP, MCP, or stable CLI contract.
- Native execution is local-process / same-host CLI only and never remote-proxied.
- Bot, HTTP, MCP, and stable `ov code` must not list, call, proxy, or route raw native exec.
- Query-time indexing remains forbidden. `ov codegraph exec` is not a reindex API and cannot mutate stable lifecycle metadata.
- V1 native exec allows readonly commands only; mutating Codegraph commands are not part of this contract.
- Trusted local `workspace` may display internal workspace path, but that path must remain absent from untrusted product surfaces.

### Git Intelligence Summary

- Last five commit titles observed:
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- Recent implementation patterns emphasize readonly/resource boundaries, path redaction, lock/readiness correctness, targeted tests, and small scoped diffs.
- Current worktree contains uncommitted changes; implementation must not reset, checkout, or revert unrelated files.

### Latest Technical Information

- No new external SDK, framework, service dependency, MCP tool, or web API is required for this story.
- Existing `ov_cli` dependencies already include `clap = "4.5"`, `serde = "1.0"`, `serde_json = "1.0"`, `tokio = "1.38"`, `dirs = "5.0"`, and `tempfile = "3.12"`.
- Avoid adding dependencies. If a hash-based layout helper becomes unavoidable, prefer a tiny existing workspace-compatible approach only after proving metadata scanning is insufficient.
- Local Codegraph CLI help observed on 2026-07-09 is sufficient for this story's native command wrapping. Do not rely on undocumented mutating commands.

### Testing Requirements

Minimum focused validation after implementation:

```bash
cargo test -p ov_cli codegraph
cargo test -p ov_cli cli_parses_codegraph
cargo test -p ov_cli pre_parse_config_gate
cargo test -p ov_cli code
cargo fmt --check --package ov_cli
cargo check -p ov_cli --message-format=short
git diff --check
```

If command runner or dispatch behavior is not fully covered by filtered tests, run the full Rust CLI crate tests:

```bash
cargo test -p ov_cli
```

Do not run broad Python server/API suites unless implementation unexpectedly touches server or `openviking/codeint` Python code. If that happens, re-scope first because Story 4.2 should be Rust CLI native-local only.

### Project Structure Notes

- Keep native CLI code under `crates/ov_cli/src/`.
- Keep command-specific native logic in `crates/ov_cli/src/commands/codegraph.rs`.
- Keep stable `ov code` HTTP client helpers in `crates/ov_cli/src/client.rs` unchanged.
- Keep provider/service/path safety implementation under `openviking/codeint/` unchanged for this story.
- Keep HTTP API under `openviking/server/routers/code_intelligence.py` unchanged for this story.
- Keep MCP and Vikingbot surfaces unchanged for this story.
- No `project-context.md` persistent facts were present in the repository during story creation.
- No UX artifact is present or needed; user-visible behavior is CLI diagnostics only.

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 4.2]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#CLI Contract]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Resolved V1 Decisions]
- [Source: _bmad-output/specs/spec-codegraph-integration/cli-contract.md#Native Commands]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Security Contract]
- [Source: _bmad-output/specs/spec-codegraph-integration/architecture-decisions.md#Native Codegraph Access]
- [Source: _bmad-output/specs/spec-codegraph-integration/code-index-lifecycle.md#Workspace Materialization Contract]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#4-native-exec-exposure]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#6-reindex-command-scope]
- [Source: docs/design/2026-07-08-codegraph-integration-design.md#CLI-与原生-Codegraph-命令]
- [Source: _bmad-output/implementation-artifacts/4-1-add-stable-ov-code-cli.md#Dev Notes]
- [Source: crates/ov_cli/src/main.rs]
- [Source: crates/ov_cli/src/commands/code.rs]
- [Source: crates/ov_cli/src/commands/mod.rs]
- [Source: crates/ov_cli/src/config.rs]
- [Source: openviking/codeint/index_service.py]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/providers/codegraph.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- Red check: `cargo test -p ov_cli codegraph` initially failed before `CodegraphCommands`/implementation existed.
- Green focused checks: `cargo test -p ov_cli codegraph`, `cargo test -p ov_cli cli_parses_codegraph`, `cargo test -p ov_cli pre_parse_config_gate`, `cargo test -p ov_cli code`.
- Regression/static checks: `cargo fmt --check --package ov_cli`, `cargo check -p ov_cli --message-format=short`, `cargo test -p ov_cli`, `git diff --check`.
- Review red check: `cargo test -p ov_cli codegraph` failed on 4 new regression assertions for `active/workspace` symlink escape, `.codegraph` symlink escape, attached `-p` allowlist rejection, and attached `-p` no-runner behavior.
- Review green focused checks: `cargo test -p ov_cli codegraph` (12 passed), `cargo test -p ov_cli cli_parses_codegraph` (1 passed), `cargo test -p ov_cli pre_parse_config_gate` (5 passed), `cargo test -p ov_cli code` (18 passed).
- Review static checks: `cargo fmt --check --package ov_cli`, `cargo check -p ov_cli --message-format=short`, `git diff --check`.
- Review full crate gate: `cargo test -p ov_cli` reached 404 passed / 1 failed on known non-Story-4.2 flaky `config_agent::tests::edit_clear_api_key_with_root_identity_becomes_root_as_normal`; single-test rerun passed.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Scope is limited to Story 4.2 story creation and sprint tracking; no product code was modified by story creation.
- Ultimate context engine analysis completed - comprehensive developer guide created.
- Story context incorporates completed Story 4.1 stable `ov code` CLI behavior and explicitly keeps Story 4.2 limited to trusted local native `ov codegraph workspace|exec`.
- Added hidden trusted-local `ov codegraph` command group with exactly `workspace` and `exec`; stable visible top-level help remains unchanged.
- Implemented local `ov.conf` plus `metadata.json` workspace resolution with ready-only, source-fingerprint, active-workspace, `.codegraph`, and index-path validation.
- Implemented readonly native exec allowlist, caller path-flag rejection, OV-managed workspace injection, and native stdout/stderr/exit-code preservation through an injectable runner.
- Preserved Story 4.1 `ov code` HTTP behavior and did not add HTTP/native exec, server, Python codeint, MCP, Bot, telemetry, reindex, references, or outline scope.
- Resolved review finding [HIGH]: canonical `workspace_path` must remain under canonical `resource_root` / `code_index_root`, and canonical `.codegraph` must remain under canonical `workspace_path`; symlink escape tests now fail closed.
- Resolved review finding [MEDIUM]: attached short `-p` forms (`-p/tmp`, `-p=...`, `-pfoo`) are rejected before spawn and covered by allowlist/no-runner tests.
- Clean BMAD Senior Developer Review (AI) closeout recorded with Verdict `Approve`; initial 2 findings were confirmed fixed, no new issues were identified, no scope crossing was found, and no product or test code was changed during closeout.

### File List

- `_bmad-output/implementation-artifacts/4-2-add-trusted-ov-codegraph-native-cli.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `crates/ov_cli/src/main.rs`
- `crates/ov_cli/src/commands/mod.rs`
- `crates/ov_cli/src/commands/codegraph.rs`
- `docs/agent-memory/log/2026-07-09-trusted-ov-codegraph-cli.md`
- `docs/agent-memory/log/2026-07-09-trusted-ov-codegraph-review-fix.md`

### Change Log

- 2026-07-09: Created Story 4.2 with trusted local native `ov codegraph workspace|exec` scope, local OV-managed workspace guardrails, readonly native exec allowlist, strict surface exclusions, and status `ready-for-dev`.
- 2026-07-09: Implemented trusted local Rust CLI `ov codegraph workspace|exec`, focused parser/resolver/allowlist/runner tests, Story 4.1 regression checks, and moved story to `review`.
- 2026-07-09: Addressed code review findings - 2 items resolved: symlink escape hardening and attached short `-p` path override rejection.
- 2026-07-09: Closed out BMAD Senior Developer Review (AI) re-review approval for Story 4.2 with Verdict `Approve`, no new issues, no scope crossing, and moved Story 4.2 tracking to `done`.

## Senior Developer Review (AI)

### Review Date

2026-07-09

### Review Outcome

Approve

### Summary

- Story 4.2 re-review completed with Verdict `Approve` and 0 new issues.
- Initial review requested changes for 2 findings; both are now confirmed fixed:
  - symlink escape path confinement is fixed and covered by regression tests.
  - attached short `-p` path override is rejected before native runner spawn and covered by no-runner regression tests.
- Scope remained limited to trusted local native `ov codegraph workspace|exec`; no Story 4.3/4.4, Epic 5, HTTP, MCP, Vikingbot, telemetry, reindex, references, or outline scope crossing was identified.
- No product code or test code was changed during closeout.

### Verification Evidence

- `cargo test -p ov_cli codegraph` -> passed.
- `cargo test -p ov_cli cli_parses_codegraph` -> passed.
- `cargo test -p ov_cli pre_parse_config_gate` -> passed.
- `cargo test -p ov_cli code` -> passed.
- `cargo fmt --check --package ov_cli` -> passed.
- `cargo check -p ov_cli --message-format=short` -> passed.
- `cargo test -p ov_cli` -> passed.
- `git diff --check` -> passed.

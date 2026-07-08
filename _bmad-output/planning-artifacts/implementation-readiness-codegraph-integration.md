---
status: ready-for-implementation
sourceDesign: ../../docs/design/2026-07-08-codegraph-integration-design.md
sourceSpike: ../../docs/design/2026-07-08-codegraph-spike-results.md
sourceContractFreeze: ../../docs/design/2026-07-08-codegraph-v1-contract-freeze.md
sourceEpics: epics.md
checkedAt: 2026-07-08
---

# Implementation Readiness: OpenViking Codegraph Integration

## Verdict

Product implementation is **ready for Epic 2** after Story 1.1 and Story 1.2 are `done`. The V1 contracts are frozen in `docs/design/2026-07-08-codegraph-v1-contract-freeze.md`; implementation stories must follow that artifact unless a later correct-course/spec update explicitly revises it.

The prior status `blocked-for-product-implementation` is cleared. Remaining risks are intentionally deferred and non-blocking for V1 implementation.

## Resolved Blockers

1. **Workspace materialization and path mapping are closed.** V1 uses an OV data-dir owned clean source snapshot with full-copy semantics. Reflink/copy-on-write may be an internal optimization only. `ResourceSnapshotBuilder` must copy from the materialized resource tree through OpenViking resource APIs, write a filtered source manifest, and derive `source_fingerprint` from that manifest. Provider paths map workspace-relative -> resource-relative -> `viking://resources/...`; unmapped paths are filtered fail-closed.

2. **Configuration and API schema names are closed.** V1 uses provider-neutral `code_intelligence.enabled` with nested `provider`, `build_on_add_resource`, and `wait` fields. `provider=codegraph` is the only V1 provider. Existing forbid-extra validation must reject unknown fields.

3. **Existing `/api/v1/code/*` compatibility is closed.** V1 Code Intelligence uses `/api/v1/code-intelligence/*`. Existing AST routes `/api/v1/code/outline`, `/api/v1/code/search`, and `/api/v1/code/expand` remain unchanged and require regression coverage.

4. **Path leakage controls are specified as implementation acceptance tests.** The V1 redaction matrix covers home paths, temp upload paths, OV data-dir paths, source checkout paths, outside-workspace paths, symlink escapes, URI segment attacks, provider metadata, OV-generated docs, and unmapped provider nodes across service, HTTP, MCP, Bot, and stable CLI surfaces.

5. **Index lifecycle state machine is specified.** V1 statuses are `missing`, `building`, `ready`, `stale`, `failed`, and `incompatible`; transitions require per-resource build locks, staging build directories, atomic metadata writes, and no false-ready state.

6. **Readonly tool boundary is specified.** Bot/HTTP/MCP/stable CLI consume `CodeIntelligenceService`; raw native exec is trusted-local CLI only. Code tools accept only `viking://resources/...` and enforce budgets independent from `openviking_multi_read`.

7. **Provider backend and operation scope are closed.** V1 uses Codegraph CLI JSON through the provider adapter. In-scope operations are `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`. Codegraph-backed `references` and `outline` are deferred until a JSON-capable provider contract or separate adapter strategy is proven. Direct SQLite runtime backend is deferred.

8. **Stale and fallback behavior are closed.** Queries only use `ready` indexes. `missing`, `building`, `stale`, `failed`, and `incompatible` return fallback/status metadata and sanitized user warnings; queries never build or rebuild indexes.

## Deferred But Non-Blocking

- Disk quota, garbage collection, retention, and migration policy. V1 layout must keep future cleanup possible.
- Git URL indexing.
- User-scoped private resource indexes and fine-grained path ACL.
- New realtime watcher; V1 uses existing resource lifecycle/reindex hooks.
- Dedicated global `ov code reindex` convenience command.
- Direct SQLite runtime backend.
- stale-but-labeled query results.
- Codegraph-backed `references` and `outline` endpoints. Existing AST `/api/v1/code/outline|search|expand` remain compatible but are not part of Code Intelligence V1.
- Full Studio/admin UI for warning display beyond persisted metadata and existing observability surfaces.

## Required Epic 2 Implementation Contracts

- Use `docs/design/2026-07-08-codegraph-v1-contract-freeze.md` as the implementation contract.
- Do not start query-time indexing.
- Do not expose absolute local paths, workspace paths, raw native output, or unmapped provider paths to Bot/HTTP/MCP/stable CLI.
- Preserve existing AST `/api/v1/code/*` behavior.
- Keep provider-specific CLI/schema assumptions inside the Codegraph provider adapter.
- Implement only the V1 operation matrix: `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`.
- Add tests for config validation, source snapshot manifest/fingerprint, state transitions, atomic metadata/failure behavior, strict URI boundaries, external status allowlist, redaction, fallback, stale triggers, provider command fixtures, and existing AST API compatibility.

## Sprint Gate

Epic 2 product-code implementation may start only after Story 1.1 and Story 1.2 are `done` in sprint tracking and reviewer findings are resolved. Planning-only drafting may use the contract while Story 1.2 is in `review`, but production code changes must wait for `done`.

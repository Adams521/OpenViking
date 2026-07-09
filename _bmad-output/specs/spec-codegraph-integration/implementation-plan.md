# Implementation Plan

## Phase 0: Spike

- Validate Codegraph CLI/DB/schema capabilities in an OV-managed workspace.
- Test `xs-perception`-class symbol definition, callers, callees, and impact.
- Prove path mapping from workspace-relative paths to `viking://resources/...`.
- Capture query latency and failure behavior.

## Phase 1: Index Lifecycle

- Add `CodeIndexService`.
- Add metadata/status persistence for code indexes.
- Create the OV-managed layout: `<ov-data-dir>/code_indexes/<account>/<resource>/active/workspace`, `active/.codegraph`, `builds/`, `metadata.json`, and `build.lock`.
- Add the minimal Codegraph provider probe/build adapter needed by lifecycle code: binary/version/schema/capability checks, OV-managed index path validation, build invocation, terminal error normalization, and false-ready prevention.
- Hook local directory `add_resource` to optional code index build.
- Preserve top-level `add_resource` `wait` for normal resource ingestion/semantic queue behavior. Implement nested `code_intelligence.wait` only for code intelligence builds when `code_intelligence.enabled=true` and `build_on_add_resource=true`.
- Return warnings when Codegraph fails but resource import succeeds.

## Phase 2: Stable Code Intelligence API

- Add `CodeIntelligenceProvider` protocol.
- Expand `CodegraphProvider` from the Epic 2 probe/build adapter to stable query operations.
- Add `CodeIntelligenceService`.
- Add HTTP API.
- Add unit tests for result normalization, path mapping, fallback, and path redaction.

## Phase 3: CLI and MCP

- Add stable `ov code status/symbols/definition/callers/callees/impact`.
- Add trusted `ov codegraph workspace/exec`.
- Expose MCP code tools through stable OV contracts only.

## Phase 4: Bot Integration

- Add readonly code tools to Vikingbot.
- Extend `qa_readonly` allowlist.
- Add QueryRouter hard rules and structured LLM fallback for ambiguous prompts.
- Add hybrid response assembly using OV search/read plus code evidence.

## Phase 5: Maintenance

- Add telemetry/observer status for code indexes.
- Add rebuild/stale handling through existing OV lifecycle.
- Add provider compatibility regression coverage for version/schema/capability drift.
- Later evaluate user-scoped resources, Git URL imports, and path ACL.

## Suggested Epic Shape

1. Foundation and spike validation.
2. Index lifecycle, minimal provider probe/build adapter, and resource metadata.
3. Stable provider-backed query service.
4. CLI/MCP/Bot consumption and trusted native workspace access.
5. Operations compatibility, stale/rebuild handling, and provider regression coverage.

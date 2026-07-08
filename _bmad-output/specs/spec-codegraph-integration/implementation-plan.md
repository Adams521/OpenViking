# Implementation Plan

## Phase 0: Spike

- Validate Codegraph CLI/DB/schema capabilities in an OV-managed workspace.
- Test `xs-perception`-class symbol definition, callers, callees, and impact.
- Prove path mapping from workspace-relative paths to `viking://resources/...`.
- Capture query latency and failure behavior.

## Phase 1: Index Lifecycle

- Add `CodeIndexService`.
- Add metadata/status persistence for code indexes.
- Hook local directory `add_resource` to optional code index build.
- Implement `wait=true` ready/failed behavior.
- Return warnings when Codegraph fails but resource import succeeds.

## Phase 2: Stable Code Intelligence API

- Add `CodeIntelligenceProvider` protocol.
- Add `CodegraphProvider`.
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

- Add provider version/schema/capability probe.
- Add telemetry/observer status for code indexes.
- Add rebuild/stale handling through existing OV lifecycle.
- Later evaluate user-scoped resources, Git URL imports, and path ACL.

## Suggested Epic Shape

1. Foundation and spike validation.
2. Index lifecycle and resource metadata.
3. Stable provider-backed query service.
4. CLI/MCP surfaces and native workspace access.
5. Bot routing, tools, fallback UX, and security hardening.

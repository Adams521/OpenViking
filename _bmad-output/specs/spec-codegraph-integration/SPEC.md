---
id: SPEC-codegraph-integration
companions:
  - architecture-decisions.md
  - code-index-lifecycle.md
  - api-contract.md
  - provider-adapter.md
  - path-security-budget.md
  - bot-routing.md
  - cli-contract.md
  - operational-contract.md
  - implementation-plan.md
  - risk-register.md
sources:
  - ../../../docs/design/2026-07-08-codegraph-integration-design.md
  - ../../../docs/design/2026-07-08-codegraph-v1-contract-freeze.md
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents listed in frontmatter are for traceability only.

# OpenViking Codegraph Integration

## Why

OpenViking can ingest code resources today, but large C++ repositories need symbol, definition, call graph, and impact evidence that AST summaries, vector search, grep, and file reads cannot provide quickly or reliably. Users can tolerate slower import when code intelligence is enabled, but code questions must never pause to build an index.

## Capabilities

- **CAP-1**
  - **intent:** OpenViking can build and track an OV-managed Codegraph index for a local directory code resource during `add_resource` or resource reindex lifecycle.
  - **success:** A local code resource with code intelligence enabled records index metadata and reaches `ready`, `failed`, or `incompatible` without making the resource import itself fail on Codegraph errors.

- **CAP-2**
  - **intent:** Clients can query stable Code Intelligence V1 operations for status, symbols, definitions, callers, callees, and bounded impact evidence. Codegraph-backed references and outline are deferred until a provider contract proves them.
  - **success:** A query against a `ready` index returns mapped code evidence without starting any index build, and a query against a non-ready index returns a fallback or status response.

- **CAP-3**
  - **intent:** Bot, CLI, HTTP API, and MCP use the same OpenViking code intelligence service contract instead of calling naked Codegraph directly.
  - **success:** Each surface can perform at least status plus one symbol-navigation query through the shared service and receives the same normalized result model.

- **CAP-4**
  - **intent:** Vikingbot can route code-structure, knowledge, exact-text, and hybrid questions to the appropriate readonly OV tools.
  - **success:** Bot route tests show code-structure prompts use code intelligence tools, document prompts use OV search/read, hybrid prompts combine both, and `qa_readonly` exposes no write or shell capability.

- **CAP-5**
  - **intent:** Codegraph failures, stale indexes, unavailable providers, and incompatible schemas degrade to existing OV search/read behavior with visible operator evidence.
  - **success:** Failure-path tests show user-visible fallback notices, warning logs with resource/provider/error context, and no leaked absolute local paths.

- **CAP-6**
  - **intent:** Trusted local users can reach OV-managed Codegraph workspaces and native Codegraph execution while product surfaces remain bound to stable OV APIs.
  - **success:** CLI commands can report a resource's Codegraph workspace and run trusted native operations locally, while Bot/HTTP/MCP do not expose raw local workspace paths or raw provider output.

## Constraints

- First release supports local directory resources only.
- First release excludes Git URL import indexing, user-scoped private resource indexes, fine-grained path ACL, and a new realtime watcher.
- Codegraph indexes live under the OV data directory and do not reuse or expose a user's source checkout `.codegraph`.
- Query execution never builds an index; index work belongs to `add_resource`, explicit reindex, or existing OV watch/reindex triggers.
- Top-level `add_resource` `wait` continues to wait for normal resource ingestion and semantic/vector queue behavior. Nested `code_intelligence.wait` controls only code intelligence build completion, and only when `code_intelligence.enabled=true` and `code_intelligence.build_on_add_resource=true`.
- If code intelligence build-on-add is disabled or code intelligence is disabled, nested `code_intelligence.wait` does not trigger a code index build. If code indexing is enabled and fails, resource import still succeeds with warnings.
- User-visible results include only `viking://resources/...` URIs, relative paths, line numbers, capped snippets, and normalized metadata.
- Unmapped provider results are filtered rather than returned with absolute paths.
- Codegraph is a replaceable provider behind `CodeIntelligenceProvider`; clients do not depend on provider DB schema or CLI output.
- Code intelligence tools are readonly and enforce strict resource URI boundaries.

## Non-goals

- Reimplementing Codegraph's graph engine in OpenViking.
- Wrapping every Codegraph native command as a stable OV product API.
- Guaranteeing compiler-perfect C++ semantic resolution for templates, macros, conditional compilation, virtual dispatch, or callback targets.
- Making Bot or HTTP clients execute raw Codegraph commands.
- Solving cross-account resource authorization beyond OpenViking's current resource access model.

## Success signal

An `xs-perception`-class local C++ repository can be imported with code intelligence enabled, then queried for symbol definitions and caller/callee relationships through Bot, CLI, HTTP, or MCP without query-time indexing. If Codegraph is broken or incompatible, the same question falls back to OV search/read with a clear notice, warning logs, and no absolute local path leakage.

## Assumptions

- Codegraph can be installed and invoked by the OpenViking runtime for local workspaces.
- Codegraph provides enough C++ symbol, call, include, and reference coverage to serve as the first code intelligence provider for large C++ repositories.
- OV has or can create a stable data directory area for account/resource-scoped code index workspaces.
- Initial multi-user behavior is account-shared resource indexing, not per-user private resource indexing.

## Resolved V1 Decisions

- Public enablement uses provider-neutral `code_intelligence.enabled`; `codegraph` is only the V1 provider value.
- OV data-dir workspaces use clean full-copy source snapshot semantics from imported resource materialized contents under `<ov-data-dir>/code_indexes/<account>/<resource>/active/workspace`, with `active/.codegraph`, `builds/`, `metadata.json`, and `build.lock`. Reflink/copy-on-write may be an internal optimization only.
- V1 uses Codegraph CLI JSON as the runtime provider backend. In-scope stable operations are `status`, `symbols`, `definition`, `callers`, `callees`, and `impact`; Codegraph-backed `references` and `outline` are deferred until a JSON-capable provider contract is proven.
- Epic 2 includes the minimal provider probe/build adapter needed to classify `incompatible`, avoid false-ready metadata, and run build lifecycle checks before the full Epic 3 query service.
- `ov codegraph workspace/exec` is trusted local-process/same-host CLI only. V1 native exec allows readonly Codegraph commands only and is never exposed through HTTP, Bot, or MCP.
- Codegraph failure warning/status metadata persists internally and external status uses a sanitized allowlist DTO.
- V1 does not add a global `ov code reindex`; existing resource lifecycle/reindex hooks or resource-scoped extensions own rebuilds.
- Stale indexes return fallback and do not return stale code evidence.

---
sourceSpec: ../specs/spec-codegraph-integration/SPEC.md
sourceDesign: ../../docs/design/2026-07-08-codegraph-integration-design.md
---

# OpenViking Codegraph Integration PRD

## Product Goal

Enable OpenViking to answer large codebase questions with structural code evidence while preserving existing resource ingestion, search/read fallback, and path-safety guarantees.

## Functional Requirements

FR1: Local directory resources can opt into provider-backed code intelligence during `add_resource` or reindex.

FR2: OpenViking stores code indexes in an OV-managed data-dir workspace and tracks per-resource status metadata.

FR3: Codegraph build failure does not fail resource import, but returns user-visible warning data and records warning logs.

FR4: Query paths use only `ready` indexes and never start index construction.

FR5: Stable Code Intelligence V1 operations support status, symbols, definition, callers, callees, and bounded impact evidence. Codegraph-backed references and outline are deferred until a provider contract proves them; existing AST `/api/v1/code/outline|search|expand` remains compatible.

FR6: Bot, CLI, HTTP, and MCP consume the same `CodeIntelligenceService` contract.

FR7: Codegraph provider compatibility is checked through version/schema/capability probe.

FR8: Failed, stale, missing, or incompatible indexes degrade to OV search/read/grep with user-visible notice and operator warning logs.

FR9: User-visible responses map code evidence to `viking://resources/...` URIs with relative paths, line numbers, and bounded snippets.

FR10: Unmapped provider paths and absolute local paths are filtered from product responses.

FR11: Trusted local CLI can expose `ov codegraph workspace/exec` for native Codegraph use; Bot/HTTP/MCP do not expose raw native execution.

FR12: Vikingbot routes code-structure, knowledge, exact-text, and hybrid questions to the appropriate readonly OV tools.

FR13: `qa_readonly` permits only strict-resource readonly code tools and no shell/write/raw-local-file capability.

FR14: Existing AST code APIs remain compatible; code intelligence avoids ambiguous `/api/v1/code` route conflicts.

## Non-Functional Requirements

NFR1: Code queries must be fast enough to avoid query-time indexing; latency should be measured in Sprint 0 before product rollout.

NFR2: Path redaction is fail-closed; no untrusted response may contain a local absolute path or OV internal workspace path.

NFR3: Provider-specific schema and CLI assumptions stay inside provider adapters.

NFR4: Index metadata writes and status transitions must be atomic enough to avoid false `ready` states.

NFR5: The design must preserve existing OV search/read behavior as fallback.

NFR6: Code tool output must enforce snippet, node, impact, and character budgets independent from `openviking_multi_read`.

NFR7: Warning logs and telemetry must include enough provider/resource context for administrators without leaking sensitive paths.

NFR8: Disk growth must be explicitly acknowledged and bounded by opt-in indexing, excludes, and later cleanup policy.

## Scope

In scope for V1: local directory resource indexing, Codegraph provider adapter, stable code intelligence service/API, trusted CLI, MCP readonly tools, Vikingbot routing, fallback, redaction, and observability hooks.

Out of scope for V1: Git URL indexing, user-scoped private indexes, fine-grained path ACL, new realtime watcher, compiler-perfect C++ semantics, and wrapping every native Codegraph command as a stable API.

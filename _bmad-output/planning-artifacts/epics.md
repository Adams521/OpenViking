---
stepsCompleted:
  - step-01-validate-prerequisites
  - step-02-design-epics
  - step-03-create-stories
  - step-04-final-validation
inputDocuments:
  - prd.md
  - architecture.md
  - ../specs/spec-codegraph-integration/SPEC.md
  - ../specs/spec-codegraph-integration/code-index-lifecycle.md
  - ../specs/spec-codegraph-integration/api-contract.md
  - ../specs/spec-codegraph-integration/path-security-budget.md
  - ../../docs/design/2026-07-08-codegraph-integration-design.md
  - ../../docs/design/2026-07-08-codegraph-v1-contract-freeze.md
---

# OpenViking - Epic Breakdown

## Overview

This document decomposes the OpenViking Codegraph integration into implementable stories. The first epic is a readiness gate; product-code development after Epic 1 must not proceed until the blocking contracts are resolved.

## Requirements Inventory

### Functional Requirements

FR1: Local directory resources can opt into provider-backed code intelligence during `add_resource` or reindex. Top-level `add_resource` `wait` still controls normal resource ingestion and semantic/vector queue behavior; nested `code_intelligence.wait` controls only code intelligence build completion.

FR2: OpenViking stores code indexes in an OV-managed data-dir workspace and tracks per-resource status metadata.

FR3: Codegraph build failure does not fail resource import, but returns user-visible warning data and records warning logs.

FR4: Query paths use only `ready` indexes and never start index construction.

FR5: Stable Code Intelligence V1 operations support status, symbols, definition, callers, callees, and bounded impact evidence. Codegraph-backed references and outline are deferred until a provider contract proves them; existing AST `/api/v1/code/outline|search|expand` remains compatible.

FR6: Bot, CLI, HTTP, and MCP consume the same `CodeIntelligenceService` contract.

FR7: Codegraph provider compatibility is checked through version/schema/capability probe before code index metadata can become `ready`.

FR8: Failed, stale, missing, or incompatible indexes degrade to OV search/read/grep with user-visible notice and operator warning logs.

FR9: User-visible responses map code evidence to `viking://resources/...` URIs with relative paths, line numbers, and bounded snippets.

FR10: Unmapped provider paths and absolute local paths are filtered from product responses.

FR11: Trusted local CLI can expose `ov codegraph workspace/exec` for native Codegraph use; Bot/HTTP/MCP do not expose raw native execution.

FR12: Vikingbot routes code-structure, knowledge, exact-text, and hybrid questions to the appropriate readonly OV tools.

FR13: `qa_readonly` permits only strict-resource readonly code tools and no shell/write/raw-local-file capability.

FR14: Existing AST code APIs remain compatible; code intelligence avoids ambiguous `/api/v1/code` route conflicts.

### NonFunctional Requirements

NFR1: Code queries must be fast enough to avoid query-time indexing; latency should be measured before product rollout.

NFR2: Path redaction is fail-closed.

NFR3: Provider-specific schema and CLI assumptions stay inside provider adapters.

NFR4: Index metadata writes and status transitions avoid false `ready` states.

NFR5: Existing OV search/read behavior remains available as fallback.

NFR6: Code tool output enforces snippet, node, impact, and character budgets.

NFR7: Warning logs and telemetry include diagnostic context without sensitive paths.

NFR8: Disk growth is opt-in and later cleanup/quota work remains possible.

### Additional Requirements

- Decide workspace materialization before product-code implementation.
- Use `/api/v1/code-intelligence/*` for V1 to avoid current `/api/v1/code/*` conflicts.
- Define request/config schema in existing forbid-extra models before accepting new options.
- Implement minimal provider probe/build adapter before add_resource build lifecycle stories depend on `incompatible` and false-ready outcomes.
- Define atomic metadata writes, per-resource build locking, and stale behavior.
- Add security tests that inject absolute local paths and assert redaction.
- Keep native Codegraph execution trusted-local only unless a future spec adds remote redaction/sandboxing.

### UX Design Requirements

No user-interface design artifact is in scope for V1. User-visible behavior is limited to CLI/API/Bot warnings and safe evidence formatting.

### FR Coverage Map

FR1: Epic 2 - configuration and lifecycle integration.

FR2: Epic 2 - workspace and metadata persistence.

FR3: Epic 2 - failure isolation and warnings.

FR4: Epic 2 and Epic 3 - query-state contract and service behavior.

FR5: Epic 3 - stable service/API.

FR6: Epic 3 and Epic 4 - shared service consumption.

FR7: Epic 2 and Epic 5 - provider probe and compatibility.

FR8: Epic 3, Epic 4, and Epic 5 - fallback, logging, and telemetry.

FR9: Epic 3 and Epic 4 - path mapping and result formatting.

FR10: Epic 3 and Epic 4 - redaction and filtering.

FR11: Epic 4 - stable CLI and trusted native CLI.

FR12: Epic 4 - Bot router.

FR13: Epic 4 - readonly allowlist and strict URI validation.

FR14: Epic 1 and Epic 3 - API compatibility decision and implementation.

## Epic List

### Epic 1: Spike And Contract Freeze

Resolve implementation blockers so the integration can be developed without guessing about workspace materialization, provider backend, route compatibility, and path safety.

**FRs covered:** FR7, FR9, FR10, FR14

### Epic 2: Resource Index Lifecycle

Allow OpenViking to create, track, wait for, fail, and rebuild code indexes for local directory resources without breaking normal resource ingestion.

**FRs covered:** FR1, FR2, FR3, FR4, FR7

### Epic 3: Stable Code Intelligence Service And API

Expose provider-backed code intelligence through normalized service and HTTP contracts with fallback and path-safety enforcement.

**FRs covered:** FR4, FR5, FR6, FR7, FR8, FR9, FR10, FR14

### Epic 4: CLI MCP And Bot Consumption

Expose the stable service to CLI, MCP, and Vikingbot while keeping native Codegraph access trusted-local and readonly bot access safe.

**FRs covered:** FR6, FR8, FR9, FR10, FR11, FR12, FR13

### Epic 5: Operations Compatibility And Maintenance

Make the integration observable, rebuildable, and resilient to Codegraph upgrades and resource changes.

**FRs covered:** FR2, FR7, FR8

## Epic 1: Spike And Contract Freeze

Resolve implementation blockers so the integration can be developed without guessing.

### Story 1.1: Validate Codegraph Workspace Spike

As an OpenViking maintainer,
I want evidence that Codegraph can run against an OV-managed workspace,
So that later stories do not build on an untested indexing model.

**Acceptance Criteria:**

**Given** a local C++ code resource candidate and an OV data-dir workspace location
**When** the spike builds or reuses a Codegraph index in that workspace
**Then** the spike records provider version, schema/capability evidence, build outcome, and definition/callers/callees query examples.

**Given** provider results include file paths
**When** the spike maps them back to resource-relative paths
**Then** the spike records which mapping approach worked and which path shapes failed.

### Story 1.2: Freeze V1 Integration Contracts

As an OpenViking maintainer,
I want the remaining product and architecture decisions closed,
So that implementation stories have explicit acceptance criteria.

**Acceptance Criteria:**

**Given** the current spec open questions
**When** this story completes
**Then** decisions exist for enablement naming, workspace materialization, native exec exposure, warning persistence, reindex command scope, stale behavior, and existing AST API compatibility.

**Given** the readiness blockers
**When** this story completes
**Then** the planning artifacts state which blockers are resolved and which remain intentionally deferred.

## Epic 2: Resource Index Lifecycle

Allow OpenViking to manage code index lifecycle for local directory resources.

### Story 2.1: Add Code Index Models And Configuration

As an OpenViking administrator,
I want code intelligence configuration and status models,
So that code indexing can be enabled and inspected without ad hoc fields.

**Acceptance Criteria:**

**Given** config/request schemas use forbid-extra validation
**When** code intelligence fields are added
**Then** valid fields parse and invalid provider/options are rejected with clear validation errors.

**Given** code index metadata is persisted
**When** status is read
**Then** it supports `missing`, `building`, `ready`, `stale`, `failed`, and `incompatible`.

### Story 2.2: Add Provider Probe And Build Adapter

As an OpenViking maintainer,
I want a minimal Codegraph provider probe/build adapter in the index lifecycle,
So that lifecycle stories can classify incompatible providers and avoid false-ready indexes before stable query APIs exist.

**Acceptance Criteria:**

**Given** Codegraph is unavailable, schema-incompatible, missing required capabilities, or points outside the OV-managed workspace
**When** the lifecycle probe runs
**Then** metadata records `incompatible` or `failed` with a structured sanitized reason and never records `ready`.

**Given** Codegraph probe, build, path mapping sanity check, or metadata validation fails
**When** a build lifecycle completes
**Then** `active/` is not promoted, terminal metadata is written, and resource import remains usable with warnings.

### Story 2.3: Create OV Managed Code Workspace And Metadata

As an OpenViking operator,
I want per-resource index workspaces in the OV data directory,
So that indexes are lifecycle-owned by OV and not tied to user source checkouts.

**Acceptance Criteria:**

**Given** a local directory resource and a selected materialization strategy
**When** an index workspace is created
**Then** it uses `<ov-data-dir>/code_indexes/<account>/<resource>/active/workspace`, `active/.codegraph`, `builds/`, `metadata.json`, and `build.lock`.

**Given** metadata is exposed externally
**When** API or CLI returns status
**Then** absolute workspace/index paths are not returned to untrusted clients.

### Story 2.4: Hook add_resource To Optional Index Build

As an OpenViking user,
I want `add_resource` to optionally build code intelligence for local code directories,
So that later code queries are fast.

**Acceptance Criteria:**

**Given** a local directory resource with code intelligence enabled
**When** `add_resource` runs
**Then** normal resource import still runs and a code index build is scheduled or executed according to wait mode.

**Given** `code_intelligence.enabled=false` or `code_intelligence.build_on_add_resource=false`
**When** `add_resource` runs with any nested `code_intelligence.wait` value
**Then** no code index build is triggered by the nested wait setting.

**Given** a non-local or unsupported resource
**When** `add_resource` runs
**Then** code index status remains `missing` or unsupported without failing import.

### Story 2.5: Isolate Build Failures And Warnings

As an OpenViking user,
I want resource import to succeed even if Codegraph fails,
So that code intelligence remains an enhancement rather than a hard dependency.

**Acceptance Criteria:**

**Given** the provider build fails
**When** `add_resource` completes
**Then** the resource is usable, the response includes a warning, metadata records `failed`, and warning logs include sanitized provider/resource context.

**Given** a build fails with local paths in the error
**When** the warning is returned to a user
**Then** user-visible text excludes absolute local paths.

### Story 2.6: Implement wait And stale Semantics

As an OpenViking client,
I want predictable wait and stale behavior,
So that queries never surprise users with hidden index builds.

**Acceptance Criteria:**

**Given** top-level `add_resource` `wait=true`
**When** code intelligence is disabled or `build_on_add_resource=false`
**Then** completion only follows normal resource ingestion/semantic queue wait behavior and does not trigger a code index build.

**Given** nested `code_intelligence.wait=true`
**When** code intelligence is enabled and `build_on_add_resource=true`
**Then** completion waits for index `ready`, `failed`, or `incompatible`.

**Given** nested `code_intelligence.wait=false` or an index is `building`
**When** a code query arrives
**Then** the query does not start a build and returns status/fallback metadata.

## Epic 3: Stable Code Intelligence Service And API

Expose normalized, safe code evidence independent of provider internals.

### Story 3.1: Expand Provider Protocol For Stable Queries

As an OpenViking maintainer,
I want the Epic 2 provider adapter expanded for stable query operations,
So that provider compatibility remains isolated while clients receive normalized code evidence.

**Acceptance Criteria:**

**Given** the Epic 2 probe/build adapter exists
**When** stable query operations are added
**Then** provider-native parsing remains inside the adapter and upper service code consumes normalized results only.

**Given** Codegraph status/query/callers/callees/impact JSON fixtures
**When** adapter tests run
**Then** each in-scope V1 command is parsed without leaking provider-native output to product clients.

### Story 3.2: Implement Stable Code Operations

As an API client,
I want stable symbol, definition, caller, callee, and impact operations,
So that I can ask code questions without parsing provider-native output.

**Acceptance Criteria:**

**Given** an index is `ready`
**When** each stable operation is called
**Then** it returns normalized result models or empty result sets without exposing provider-native formats.

**Given** provider output changes within the supported adapter contract
**When** callers use the service
**Then** the external result shape remains stable.

### Story 3.3: Enforce Path Mapping Redaction And Budgets

As a security reviewer,
I want path mapping and budgets enforced in service code,
So that tools cannot leak local paths or return unbounded source.

**Acceptance Criteria:**

**Given** provider results contain `/home`, temp upload, OV data-dir, or outside-resource paths
**When** service results are generated
**Then** those paths are absent from user-visible output.

**Given** a query returns many nodes or long snippets
**When** results are serialized
**Then** snippet, call-chain, impact, and character budgets are enforced.

### Story 3.4: Add Code Intelligence HTTP API

As an OpenViking API client,
I want `/api/v1/code-intelligence/*` endpoints,
So that code intelligence can be consumed without conflicting with existing AST code APIs.

**Acceptance Criteria:**

**Given** current `/api/v1/code/outline|search|expand` exists
**When** code intelligence routes are added
**Then** those existing endpoints continue to work.

**Given** code intelligence endpoints receive invalid resource URIs or limits
**When** validation runs
**Then** the API rejects them with clear errors.

### Story 3.5: Implement Fallback Contract

As a code question client,
I want clear fallback metadata when code intelligence is unavailable,
So that I can degrade to OV search/read consistently.

**Acceptance Criteria:**

**Given** index status is `missing`, `building`, `stale`, `failed`, or `incompatible`
**When** a code intelligence query runs
**Then** response status and warnings identify safe fallback behavior without stack traces or local paths.

## Epic 4: CLI MCP And Bot Consumption

Expose the stable service safely to user-facing surfaces.

### Story 4.1: Add Stable ov code CLI

As a local OpenViking user,
I want `ov code ...` commands,
So that I can inspect code intelligence status and symbol evidence from the CLI.

**Acceptance Criteria:**

**Given** a resource URI
**When** `ov code status` or a symbol command runs
**Then** output uses the stable service contract and can optionally be JSON.

**Given** code intelligence is unavailable
**When** the CLI runs
**Then** it prints a fallback warning instead of failing with provider internals.

### Story 4.2: Add Trusted ov codegraph Native CLI

As a trusted local operator,
I want native Codegraph workspace and exec access,
So that advanced diagnostics can use provider-native capabilities.

**Acceptance Criteria:**

**Given** a trusted local CLI invocation
**When** `ov codegraph workspace` runs
**Then** it locates the OV-managed workspace for the resource.

**Given** Bot, HTTP, or MCP surfaces
**When** capabilities are listed
**Then** raw native exec is not exposed.

### Story 4.3: Add MCP Readonly Code Tools

As an agent using OpenViking MCP,
I want readonly code intelligence tools,
So that code questions can use structural evidence safely.

**Acceptance Criteria:**

**Given** an MCP request has a non-resource URI
**When** a code tool runs
**Then** it rejects the request.

**Given** provider output has unmapped paths
**When** MCP returns results
**Then** local paths are not visible.

### Story 4.4: Add Vikingbot Code Tools And Router

As a Vikingbot user,
I want code-structure questions routed to code intelligence and broad questions routed to hybrid evidence,
So that answers are faster and more accurate.

**Acceptance Criteria:**

**Given** a prompt asks who calls a symbol or where it is defined
**When** QueryRouter runs
**Then** it selects code intelligence.

**Given** a prompt asks for design background
**When** QueryRouter runs
**Then** it selects OV search/read.

**Given** Codegraph is unavailable
**When** Bot answers
**Then** it states that code graph intelligence is unavailable and uses fallback evidence.

## Epic 5: Operations Compatibility And Maintenance

Make the integration observable and resilient over time.

### Story 5.1: Add Telemetry And Admin Status

As an OpenViking administrator,
I want code index status and fallback events visible,
So that I can diagnose provider and indexing failures.

**Acceptance Criteria:**

**Given** a build or query fallback occurs
**When** logs and telemetry are inspected
**Then** they include resource URI, provider, version/schema if known, status, sanitized error summary, and request ID.

### Story 5.2: Integrate Reindex And Stale Handling

As an OpenViking operator,
I want resource changes to mark code indexes stale and rebuild through existing lifecycle hooks,
So that code evidence does not silently drift.

**Acceptance Criteria:**

**Given** a resource fingerprint or revision changes
**When** existing reindex/watch lifecycle runs
**Then** the code index is marked stale and rebuilt or reported unavailable according to configuration.

### Story 5.3: Add Provider Compatibility Regression Suite

As an OpenViking maintainer,
I want provider compatibility tests,
So that Codegraph upgrades do not break clients unexpectedly.

**Acceptance Criteria:**

**Given** simulated provider versions, schemas, and partial capabilities
**When** the compatibility suite runs
**Then** supported providers pass and unsupported providers return `incompatible` with stable fallback behavior.

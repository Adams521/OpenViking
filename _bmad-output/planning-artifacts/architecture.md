---
sourceSpec: ../specs/spec-codegraph-integration/SPEC.md
sourceDesign: ../../docs/design/2026-07-08-codegraph-integration-design.md
---

# OpenViking Codegraph Integration Architecture

## Core Decision

Add a provider-backed `openviking/codeint` layer. Codegraph is the first provider; clients bind to OpenViking contracts, not Codegraph schema or native CLI output.

## Proposed Modules

```text
openviking/codeint/
  __init__.py
  models.py
  service.py
  index_service.py
  path_mapping.py
  providers/
    base.py
    codegraph.py

openviking/server/routers/code_intelligence.py
bot/vikingbot/agent/tools/ov_code.py
```

## Index Workspace

Code indexes live under the OV data directory:

```text
<ov-data-dir>/code_indexes/<account_id>/<resource_id_or_hash>/
  active/
    workspace/
    .codegraph/
  builds/
  metadata.json
  build.lock
```

The original source checkout `.codegraph` is not reused. V1 materialization uses a clean full-copy source snapshot from the imported resource materialized tree; reflink/copy-on-write may be an internal optimization only.

## State Machine

States: `missing`, `building`, `ready`, `stale`, `failed`, `incompatible`.

Queries may use only `ready`. Queries do not build. Non-ready states return fallback/status.

## API Namespace

Use `/api/v1/code-intelligence/*` for V1 to avoid conflict with existing `/api/v1/code/outline|search|expand`.

## Provider Contract

`CodeIntelligenceProvider` exposes probe and V1 stable operations: status, symbols, definition, callers, callees, and impact. `CodegraphProvider` owns version/schema/capability checks and provider-native JSON parsing. Codegraph-backed references and outline are deferred from V1.

## Security Contract

All external results return `viking://resources/...` URI, relative path, line range, bounded snippet, and normalized metadata. Absolute source paths, temp upload paths, OV data-dir paths, and unmapped provider paths are filtered.

## Bot Contract

Bot exposes readonly `openviking_code_*` tools only. Router uses hard rules first and structured LLM routing only for ambiguous prompts. The backend chooses allowed tools; the LLM does not freely choose raw provider tools.

## CLI Contract

Stable `ov code ...` commands call the service. Trusted local `ov codegraph workspace/exec` is native, best-effort, and not exposed through Bot/HTTP/MCP.

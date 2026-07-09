# Architecture Decisions

## Service Boundary

OpenViking adds a provider-backed Code Intelligence layer instead of a Bot-specific Codegraph tool. Bot, CLI, HTTP, MCP, and future agent integrations call `CodeIntelligenceService`.

Suggested module layout:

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
openviking_cli/...
```

## Index Ownership

OV owns Codegraph indexes under the OV data directory:

```text
<ov-data-dir>/code_indexes/
  <account_id>/
    <resource_id_or_hash>/
      active/
        workspace/
        .codegraph/
      builds/
      metadata.json
      build.lock
```

`workspace` is a clean source snapshot built from imported resource materialized contents, not from the user's checkout or an upload temp path. `builds/` holds staging builds. `active/` is swapped only after provider probe, index build, path mapping sanity check, and metadata validation succeed. This avoids dependency on the original source checkout, allows resource lifecycle cleanup, and prevents exposing `/home/...` paths.

## State Model

Index status values:

- `missing`: code intelligence not enabled or not created.
- `building`: build is active; queries must not wait indefinitely or start another build.
- `ready`: provider can answer stable code intelligence queries.
- `stale`: source/resource changed and rebuild is required.
- `failed`: build or provider operation failed, but resource remains usable.
- `incompatible`: provider version/schema/capability probe failed.

Metadata stores resource URI, account ID, provider, provider version, schema version, capabilities, status, internal workspace/index paths, source fingerprint or resource revision, timestamps, and sanitized last error. External status surfaces expose only an allowlist DTO and never expose workspace/index paths or provider raw output.

## Stable Operations

Stable OV code APIs:

- `status`
- `symbols`
- `definition`
- `callers`
- `callees`
- bounded `impact`

The first HTTP surface should include:

```text
GET/POST /api/v1/code-intelligence/status
POST     /api/v1/code-intelligence/symbols
POST     /api/v1/code-intelligence/definition
POST     /api/v1/code-intelligence/callers
POST     /api/v1/code-intelligence/callees
POST     /api/v1/code-intelligence/impact
```

Codegraph-backed `references` and `outline` are deferred from V1. Existing `/api/v1/code/outline|search|expand` AST routes remain compatible.

## Path Mapping

Provider file paths are mapped from workspace-relative paths to `viking://resources/...` file URIs. Results that cannot be mapped back into the resource are filtered or marked internal and are not returned to product clients.

Snippet defaults:

- symbol snippet: at most 120 lines.
- call chain: at most 30 nodes.
- impact result: at most 50 symbols/files.
- single tool result: default 20k-40k chars.

## Provider Compatibility

`CodegraphProvider.probe()` checks provider availability, version, schema or extraction version, required JSON commands, supported capabilities, and that the index path belongs to the OV-managed workspace. Incompatible providers mark the index `incompatible` and trigger fallback without changing the upper service contract.

Multiple Codegraph versions, if needed, are handled inside the provider adapter rather than in Bot, CLI, HTTP, MCP, or prompts.

Epic 2 owns a minimal provider probe/build adapter so lifecycle stories can determine `incompatible`, `failed`, and false-ready states before the full Epic 3 query service exists. Epic 3 expands the same adapter boundary for stable query operations.

## Native Codegraph Access

Stable product commands use `ov code ...`. Trusted local/admin commands can use `ov codegraph workspace` and `ov codegraph exec` to access native Codegraph behavior in the OV-managed workspace. Raw native output is best-effort and not a Bot/HTTP/MCP contract.

# Provider Adapter

## Protocol

`CodeIntelligenceProvider` exposes:

- `probe(index_metadata) -> ProviderProbe`
- `build(build_request) -> ProviderBuildResult`
- `status(resource_uri) -> CodeIndexStatus`
- `symbols(request) -> CodeQueryResult`
- `definition(request) -> CodeQueryResult`
- `callers(request) -> CodeQueryResult`
- `callees(request) -> CodeQueryResult`
- `impact(request) -> CodeQueryResult`

The provider returns internal paths only to the service layer. The service layer maps and filters paths before external response generation.

## Probe

`probe()` verifies:

- Codegraph binary or callable backend exists.
- Provider version is known.
- Index schema version is supported.
- Required capabilities are available.
- The index path belongs to the OV-managed workspace.

Probe output:

```json
{
  "provider": "codegraph",
  "version": "x.y.z",
  "schema_version": "n",
  "capabilities": ["symbols", "definition", "callers", "callees", "impact"],
  "compatible": true
}
```

Epic 2 implements the minimal probe/build adapter before the full stable query service. That adapter must classify missing binary, unsupported version/schema/capabilities, and non-OV-managed index paths as `incompatible` or `failed` terminal metadata without allowing a false `ready` state. Epic 3 adds the stable query operations on the same provider boundary.

## Backend Choice

V1 uses Codegraph CLI JSON output. Direct SQLite runtime reads and Codegraph-backed `references`/`outline` are deferred until a future provider contract proves them. The adapter must include fixtures for `status -j`, `query -j`, `callers -j`, `callees -j`, and `impact -j`.

## Compatibility Rule

Provider schema and CLI assumptions stay in `providers/codegraph.py` and tests. Bot, HTTP, CLI stable commands, and MCP never parse provider-native output.

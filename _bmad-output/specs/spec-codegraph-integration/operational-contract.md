# Operational Contract

## add_resource Lifecycle

When code intelligence is enabled for a local directory resource:

1. OV imports the resource through the existing resource pipeline.
2. `CodeIndexService` creates an OV-managed clean source snapshot workspace in the OV data directory from imported resource materialized contents.
3. The minimal Codegraph provider probe/build adapter checks binary availability, version/schema/capabilities, and OV-managed index path ownership before invoking the build.
4. Index metadata is written with status and provider details.
5. Resource import succeeds even if Codegraph fails.

Top-level `add_resource` `wait` waits for normal OV import work and semantic/vector queue behavior. It does not by itself enable or trigger code index work.

Nested `code_intelligence.wait=true` waits for Codegraph terminal status only when `code_intelligence.enabled=true` and `code_intelligence.build_on_add_resource=true`. Terminal status means `ready`, `failed`, or `incompatible`.

When `code_intelligence.enabled=false` or `code_intelligence.build_on_add_resource=false`, nested `code_intelligence.wait` does not trigger a code index build. With nested `code_intelligence.wait=false`, add_resource may return while the index is `building`; later code queries must not start ad hoc indexing.

## Failure Behavior

When Codegraph build or query fails:

- User-facing response states that code graph intelligence is temporarily unavailable and OV search/read fallback was used or is available.
- Warning logs include resource URI, account ID if available, provider, provider version/schema if known, error summary, and request/telemetry ID.
- Internal resource metadata persists code index status and sanitized last error. External status surfaces use an allowlist DTO and do not expose workspace/index paths or provider raw output.
- No absolute workspace path is returned to the user.

## Bot Routing Contract

Bot does not call raw Codegraph. It calls OV code tools:

- `openviking_code_status`
- `openviking_code_symbols`
- `openviking_code_definition`
- `openviking_code_callers`
- `openviking_code_callees`
- `openviking_code_impact`

Routing:

- Code structure prompts use code intelligence.
- Knowledge/design/background prompts use OV search/read.
- Exact text prompts use grep/read/list.
- Broad module understanding uses hybrid search plus code intelligence.

`qa_readonly` must add only readonly code tools and must not expose shell, write, or raw local-file tools.

## Security Contract

- All code intelligence requests are scoped by resource URI.
- Local filesystem paths are internal implementation details.
- Tool outputs are budgeted separately from unrestricted multi-read behavior.
- Native Codegraph execution is trusted local-process/same-host CLI only. V1 native exec is limited to readonly Codegraph commands and is never exposed through Bot, HTTP, or MCP.
- Path filtering is fail-closed: if a path cannot be mapped to a resource URI, it is omitted from user-visible results.

## Rebuild and Staleness

The first release does not add a new watcher. OV marks code indexes stale through existing resource reindex/watch triggers, resource-scoped rebuild extensions, or content mutation hooks. A stale index causes code queries to warn and fall back until lifecycle work rebuilds it.

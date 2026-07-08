# API Contract

## Endpoint Namespace

The design originally proposed `/api/v1/code/...`, but OpenViking already has AST-style `/api/v1/code/outline`, `/api/v1/code/search`, and `/api/v1/code/expand`. V1 must avoid ambiguous routing.

Preferred V1 namespace:

```text
GET/POST /api/v1/code-intelligence/status
POST     /api/v1/code-intelligence/symbols
POST     /api/v1/code-intelligence/definition
POST     /api/v1/code-intelligence/callers
POST     /api/v1/code-intelligence/callees
POST     /api/v1/code-intelligence/impact
```

Existing `/api/v1/code/*` remains the current AST API unless a later migration spec changes it.
Codegraph-backed `references` and `outline` are deferred from V1 because no JSON-capable provider command contract has been frozen for them.

## Request Fields

Common request fields:

- `resource_uri`: must be `viking://resources/...` for V1.
- `symbol`: required for symbol-specific operations.
- `relative_path`: optional scope filter.
- `limit`: bounded integer with operation-specific maximum.
- `include_snippets`: boolean.
- `max_snippet_lines`: bounded integer, default and max controlled by service policy.

## Response Fields

Common response fields:

- `status`: `ok`, `fallback`, or `error`.
- `provider`: `codegraph` when provider participated.
- `resource_uri`.
- `results`: normalized code evidence.
- `fallback`: null or structured reason and suggested OV fallback route.
- `warnings`: user-safe warning strings.

Result fields:

- `kind`
- `name`
- `uri`
- `relative_path`
- `start_line`
- `end_line`
- `snippet`
- `metadata`

No response field exposed to untrusted clients may contain `workspace_path`, `index_path`, or an absolute local source path.

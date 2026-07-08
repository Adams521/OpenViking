# Path Security And Output Budgets

## URI Boundary

V1 accepts only `viking://resources/...` resource scope. `viking://user/{user_id}/resources/...` is out of scope until private resource indexing and ACLs are specified.

## Path Mapping

Mapping flow:

```text
provider workspace path
  -> workspace-relative path
  -> resource-relative path
  -> viking://resources/<resource>/<relative-path>
```

If any step fails, the result is filtered from user-visible output. Debug logs may include sanitized summaries, not absolute paths.

## Redaction Tests

Security tests must inject provider results containing:

- `/home/...`
- temp upload paths
- OV data-dir workspace paths
- paths outside the materialized resource

The user-visible response must contain none of them.

## Budgets

Default V1 budgets:

- symbol snippet: 120 lines maximum.
- call chain: 30 nodes maximum.
- impact: 50 symbols/files maximum.
- single tool output: 20k-40k chars by policy.

Budget enforcement is implemented in code intelligence tools, not delegated to the LLM prompt.

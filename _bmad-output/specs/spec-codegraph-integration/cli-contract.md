# CLI Contract

## Stable Commands

Stable commands use the same Code Intelligence service/API as other product surfaces:

```bash
ov code status viking://resources/xs-perception
ov code symbols viking://resources/xs-perception --query RoadHazard
ov code definition viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext
ov code callers viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext
ov code callees viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext
ov code impact viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext
```

Stable commands should support machine-readable JSON output.
Codegraph-backed `references` and `outline` are deferred from V1. Existing AST code commands or APIs may keep serving outline/search/expand compatibility separately.

## Native Commands

Trusted local users can use:

```bash
ov codegraph workspace viking://resources/xs-perception
ov codegraph exec viking://resources/xs-perception -- <codegraph-native-args>
```

Native command output is best-effort and may contain provider-native formatting. It is not a Bot, HTTP, or MCP contract. V1 native exec is local-process/same-host only and limited to readonly Codegraph commands unless a future maintenance spec adds state-mutation handling.

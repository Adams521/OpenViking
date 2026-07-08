# Bot Routing

## Tool Set

Bot exposes only stable readonly OV code tools:

- `openviking_code_status`
- `openviking_code_symbols`
- `openviking_code_definition`
- `openviking_code_callers`
- `openviking_code_callees`
- `openviking_code_impact`

`qa_readonly` adds these tools only if each enforces strict resource URI validation and no write/shell/raw-local-file capability is exposed.

## Routing Classes

- `code`: definitions, callers, callees, impact, class/function/method symbol questions, C++ qualified symbols, file + line navigation.
- `search`: design/background/docs/config/general knowledge.
- `grep_read`: exact text or file content requests.
- `hybrid`: broad implementation understanding where semantic docs and symbol evidence both matter.

## Router Contract

Hard rules run first. Ambiguous prompts may call an LLM router, but the LLM returns structured JSON only:

```json
{
  "route": "hybrid",
  "confidence": 0.78,
  "resource_scope": "viking://resources/xs-perception",
  "code_query": "BuildRoadHazardGroundProjectionContext callers callees",
  "search_query": "road hazard ground projection design"
}
```

The backend decides allowed tools from the route; the model does not freely choose raw tools.

## Fallback Copy

When Codegraph is unavailable, user-facing answers must state that code graph intelligence is temporarily unavailable and that OV search/read fallback was used. Do not expose provider stack traces to end users.

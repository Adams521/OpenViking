# Risk Register

| Risk | Impact | Mitigation |
|---|---|---|
| Codegraph schema or CLI changes | Stable API breaks if assumptions leak upward | Keep assumptions inside provider adapter, add probe and version fixtures |
| Local path leakage | Privacy/security incident | Fail-closed path mapping, redaction tests, no raw provider output in product surfaces |
| Query-time indexing | Slow first answer and bad UX | Query layer forbidden from building; lifecycle owns indexing |
| Index stale or wrong source snapshot | Incorrect code answers | Fingerprint/revision metadata, stale state, fallback or stale-labeled policy |
| Disk growth from copied workspaces | Storage exhaustion | Explicit enablement, excludes, future cleanup/quota |
| Bot oversized source output | Token/cost blowup and possible data exposure | Code tool budgets independent from multi-read |
| Provider lock-in | Future Codegraph upgrade/replacement expensive | Provider protocol, normalized result models, stable service API |
| Existing `/api/v1/code` conflict | Breaking current AST API | Use `/api/v1/code-intelligence` for V1 |
| Current upload/import model mismatch | Codegraph indexes different content than OV resource | Sprint 0 materialization decision and fixture validation |

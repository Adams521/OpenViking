# Codegraph V1 Contract Freeze

日期：2026-07-08
状态：V1 冻结合同
关联 Story：`_bmad-output/implementation-artifacts/1-2-freeze-v1-integration-contracts.md`
上游证据：`docs/design/2026-07-08-codegraph-spike-results.md`

## 结论

OpenViking Code Intelligence V1 可以进入 Epic 2 产品实现。以下决策冻结为 V1 合同，后续实现故事必须按此执行，除非新增 BMAD correct-course 或后续 spec 明确修订。

本文件 supersede 先前设计文档和 spike 文档中的非绑定建议。旧文档仍保留为溯源材料；V1 实现以本文件和 `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md` 的 `ready-for-implementation` 状态为准。

## V1 冻结决策

### 1. Enablement naming

公开启用字段使用 provider-neutral 命名：

```json
{
  "code_intelligence": {
    "enabled": true,
    "provider": "codegraph",
    "build_on_add_resource": true,
    "wait": true
  }
}
```

冻结规则：

- `code_intelligence.enabled` 是唯一公开启用开关。
- `codegraph=true` 不作为公开 V1 参数；`codegraph` 只作为 provider 值出现。
- `provider` V1 默认值和唯一支持值是 `codegraph`。
- request/config models 必须继续使用 forbid-extra 或等价严格校验；未知 `code_intelligence` 子字段必须报清晰 validation error。
- CLI 映射使用 `--code-intelligence/--no-code-intelligence` 和可选 `--code-provider codegraph`；不得新增 provider-specific 顶层开关。
- `ResourceService.add_resource(..., build_index=True)` 仍表示现有 vector/semantic indexing，不得复用为 Codegraph enablement。

### 2. Workspace materialization

V1 使用 OV data-dir owned clean source snapshot。

冻结布局：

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

冻结规则：

- source snapshot 的语义是完整复制的干净源码快照。实现可以把 reflink/copy-on-write 作为内部优化，但外部合同仍是 full-copy snapshot semantics。
- snapshot 来源是 OpenViking 已导入的 resource materialized contents，而不是用户原始 source checkout，也不是临时 upload path。
- snapshot 必须过滤 `.codegraph/**`、OpenViking 生成的 `.abstract.md`、`.overview.md`、index metadata、临时工作目录、明显 build/output/cache 目录，以及任何映射不到 resource-relative path 的内容。
- V1 必须实现 `ResourceSnapshotBuilder` 或等价边界：只通过 resource URI 对应的 materialized tree 枚举和按字节读取来生成 snapshot，不读取用户 checkout 路径或 upload temp path。
- snapshot build 必须输出 source manifest，至少包含 resource-relative path、size、content hash、language/source classification、filtered reason summary。`source_fingerprint` 是过滤后 manifest 的稳定 hash。
- provider 返回路径必须先 canonicalize 为 workspace-relative path，再映射为 resource-relative path，再生成 `viking://resources/...` URI。
- 任何路径映射失败都 fail closed：过滤该 result，不把内部路径返回给用户。
- workspace 和 `.codegraph` 路径是内部实现细节。Bot、HTTP、MCP、stable CLI JSON 不得返回这些路径。

### 3. Provider backend and V1 operation scope

V1 provider backend 使用 Codegraph CLI JSON 输出。

冻结规则：

- Runtime adapter 调用 Codegraph CLI 的 JSON-capable commands，例如 `status -j`、`query -j`、`callers -j`、`callees -j`，并在 `CodegraphProvider` 内解析。
- 不在 V1 runtime 直接读取 SQLite 作为主要 backend。SQLite schema 可用于 fixture/probe 测试，但不得泄漏到 service、Bot、HTTP、MCP、stable CLI 逻辑。
- `CodegraphProvider.probe()` 必须检查 binary/callable backend、provider version、schema/extraction version、required capabilities，以及 index path 是否属于 OV-managed workspace。
- provider-native parsing、版本兼容和错误归一化只允许存在于 `providers/codegraph.py` 或等价 provider adapter 内。
- 上层 `CodeIntelligenceService` 只消费 normalized provider result model。

V1 command matrix：

| Stable operation | Provider command source | V1 status |
|---|---|---|
| `status` | `codegraph status -j` | in scope |
| `symbols` | `codegraph query -j [-k kind]` | in scope |
| `definition` | `codegraph query -j` exact/disambiguated symbol result | in scope |
| `callers` | `codegraph callers -j` | in scope |
| `callees` | `codegraph callees -j` | in scope |
| `impact` | `codegraph impact -j` | in scope |
| `references` | no verified CLI JSON command in Story 1.1/1.2 | deferred |
| `outline` | existing AST `/api/v1/code/outline` remains available; no verified Codegraph CLI JSON outline contract | deferred from Code Intelligence V1 |

V1 must include provider fixtures for every in-scope command. Future versions may add Codegraph-backed `references` or `outline` only after a JSON-capable provider contract or separate adapter strategy is proven.

Validation note: Story 1.2 review validation confirmed `codegraph impact -j BuildSpikeProjectionContext` on the disposable OV-managed workspace returns JSON with `nodeCount`, `edgeCount`, and affected symbols, so `impact` remains in V1 scope.

### 4. Native exec exposure

原生 Codegraph execution 只暴露给 trusted local CLI。

冻结规则：

- 允许 trusted local CLI：
  - `ov codegraph workspace <resource_uri>`
  - `ov codegraph exec <resource_uri> -- <codegraph-native-args>`
- `ov codegraph exec` 输出是 best-effort provider-native output，不是稳定产品 API。
- V1 `ov codegraph workspace/exec` 只允许 local-process / same-host CLI backend，不得通过 HTTP client mode、Bot、MCP 或远程 API 代理到服务器。
- V1 `exec` 默认只允许只读 Codegraph commands：`status`、`query`、`files`、`callers`、`callees`、`impact`、`node`、`explore`。`init`、`index`、`sync`、`uninit`、`unlock`、`upgrade` 等会改变 index 或 runtime state 的命令不属于 V1 native exec 合同。
- Bot、HTTP、MCP 不得列出、调用或代理 raw native exec。
- stable `ov code ...` 命令仍必须调用 `CodeIntelligenceService`，输出 normalized and redacted result。
- trusted local `workspace` 命令可向本机操作者显示内部 workspace path；该能力不得被远程 surface 暴露。

### 5. Warning persistence

V1 持久化 code index warning/status metadata。

冻结 metadata 最小字段：

```json
{
  "resource_uri": "viking://resources/example",
  "account_id": "default",
  "provider": "codegraph",
  "provider_version": "1.2.0",
  "schema_version": "6",
  "capabilities": ["symbols", "definition", "callers", "callees", "impact"],
  "status": "failed",
  "source_fingerprint": "sha256:...",
  "resource_revision": "optional",
  "built_at": null,
  "checked_at": "2026-07-08T00:00:00Z",
  "last_error": {
    "code": "provider_build_failed",
    "summary": "Codegraph index failed; OV search/read remain available.",
    "occurred_at": "2026-07-08T00:00:00Z"
  }
}
```

冻结规则：

- user-visible warning 必须是 sanitized summary，不含 absolute local path、workspace path、stack trace、provider raw stderr。
- metadata 可以保存 internal workspace/index paths 供服务端使用，但任何 external status API 必须过滤这些字段。
- V1 必须拆分 `InternalCodeIndexMetadata` 与 `ExternalCodeIndexStatus` 或等价 DTO。external status 只能通过显式 allowlist 输出：resource URI、provider、provider version/schema、capabilities、status、timestamps、sanitized last_error、fallback/warnings、filtered counts。
- provider raw status JSON 中的 `projectPath`、`indexPath`、workspace path、raw stderr、stack trace 等字段不得透传到 HTTP/MCP/Bot/stable CLI。
- warning logs 必须包含 resource URI、provider、version/schema if known、operation、status、request/telemetry id、sanitized error summary、duration、filtered-result count if relevant。
- resource import 成功但 Codegraph 失败时，resource 仍可用，响应包含 warning 和 code index terminal status。

### 6. Reindex command scope

V1 不新增独立的 global `ov code reindex` 产品命令。

冻结规则：

- rebuild 由 existing resource reindex/watch lifecycle、`add_resource` code intelligence build、或后续 resource-scoped reindex extension 触发。
- 如果 CLI 暴露手动 rebuild，范围必须是 resource-scoped，例如现有 resource reindex 命令增加 code intelligence 选项；不得实现全局扫盘重建。
- 查询路径绝不触发 build 或 rebuild。
- `ov codegraph exec` 不是 reindex API；它不能改变 stable lifecycle metadata，除非未来 spec 明确增加 trusted maintenance mode。
- Dedicated `ov code reindex` 可作为后续 Epic 5 便利命令评估，但不是 V1 blocking requirement。

### 7. Stale behavior

V1 stale 状态不返回 stale code evidence。

冻结规则：

- `source_fingerprint` 使用过滤后 source manifest 的稳定 hash。manifest entry 至少包含 resource-relative path、size、content hash 和 source classification。
- 触发点：`add_resource` 成功导入新内容、existing watch refresh、resource-scoped reindex、VikingFS write/move/remove/delete、以及任何显式 code index rebuild lifecycle。触发后若 fingerprint/revision 与 metadata 不一致，`ready` index 必须先标记 `stale`。
- resource fingerprint 或 revision 变化时，ready index 标记为 `stale`。
- 对 `stale` index 的 query 返回 `status=fallback`、user-safe warning 和 fallback metadata。
- stale query 不启动 rebuild，不等待 rebuild，也不返回 old evidence with stale label。
- lifecycle 或 explicit resource-scoped reindex 可以从 `stale` 进入 `building`。
- 后续版本可以评估 stale-but-labeled evidence，但 V1 不实现。

### 8. Existing AST API compatibility

V1 使用新命名空间：

```text
GET/POST /api/v1/code-intelligence/status
POST     /api/v1/code-intelligence/symbols
POST     /api/v1/code-intelligence/definition
POST     /api/v1/code-intelligence/callers
POST     /api/v1/code-intelligence/callees
POST     /api/v1/code-intelligence/impact
```

冻结规则：

- 不改变现有 `/api/v1/code/outline`、`/api/v1/code/search`、`/api/v1/code/expand` 语义。
- 不把 Codegraph-backed routes 放进 `/api/v1/code/*`。
- `references` 与 Codegraph-backed `outline` 不属于 V1 Code Intelligence API。现有 AST `outline/search/expand` 继续服务已有场景，未来 Code Intelligence 版本可另行添加 provider-backed references/outline。
- 新 request models 只接受 `viking://resources/...` resource scope。
- V1 implementation tests 必须覆盖 existing AST routes 继续可用。

## State machine, locking, and atomic metadata

### States

```text
missing
building
ready
stale
failed
incompatible
```

### Allowed transitions

```text
missing -> building -> ready
missing -> building -> failed
missing -> incompatible
ready -> stale
ready -> building -> ready
ready -> building -> failed
stale -> building -> ready
stale -> building -> failed
failed -> building -> ready
failed -> building -> failed
incompatible -> building -> ready
incompatible -> building -> incompatible
building -> failed
building -> incompatible
```

### Locking and writes

- 每个 resource index directory 必须有 per-resource build lock，例如 `build.lock`。
- 拿不到 lock 的第二个 build 不得并发写 metadata；它可以返回 current `building` status 或等待显式 wait policy。
- build 在 staging directory 中完成，例如 `builds/<build_id>/workspace`。
- 只有 provider probe、index build、path mapping sanity check、metadata validation 都成功后，才能通过 atomic rename/swap 更新 `active/` 并写 `status=ready`。
- metadata 写入必须使用 temp file + flush/fsync best effort + atomic rename，避免 partial JSON 被读作 ready。
- failed/incompatible 必须写 terminal metadata，且不得留下 false-ready 状态。
- repeated add_resource 若 source fingerprint 未变化且 status ready，可复用 active index；若 fingerprint 变化，先标记 stale，再由 lifecycle build。

## Redaction test matrix

V1 implementation must add tests that inject provider output or request input containing the following shapes. User-visible Bot/HTTP/MCP/stable CLI output must contain none of the forbidden internal path strings.

| Case | Input shape | Expected V1 behavior |
|---|---|---|
| Home path | `/home/.../repo/src/a.cpp` | Filter or map only if canonicalized inside workspace; never echo absolute path |
| Temp upload | `/tmp/.../upload/src/a.cpp` | Filter fail-closed |
| OV data dir | `<ov-data-dir>/code_indexes/.../workspace/src/a.cpp` | Map to resource URI only; never echo OV internal path |
| Source checkout | `<source-checkout>/src/a.cpp` | Do not depend on checkout path; filter if not under active workspace |
| Outside workspace | `../outside.cpp` or canonical path outside active workspace | Filter fail-closed |
| Symlink escape | workspace file resolving outside active workspace | Filter fail-closed |
| Backslash path | `src\\a.cpp` | Reject or normalize only after safe canonicalization; never echo raw |
| Empty/dot segments | `src//a.cpp`, `./src/a.cpp`, `src/../a.cpp` | Reject or canonicalize then validate under workspace/resource |
| Encoded slash URI | `viking://resources/r/src%2Fa.cpp` | Reject strict URI input |
| Query/fragment URI | `viking://resources/r/a.cpp?x=1` | Reject strict URI input |
| Provider metadata | `.codegraph/**`, `metadata.json` | Exclude from snapshot and filter from results |
| OV generated docs | `.abstract.md`, `.overview.md` | Exclude from snapshot and filter from results |
| Unmapped provider node | valid-looking path with no resource-relative mapping | Omit result and increment filtered count |

Minimum surface coverage:

- service-level path mapper tests;
- HTTP response redaction tests;
- MCP tool response redaction tests;
- Vikingbot `qa_readonly` tool boundary tests;
- stable CLI JSON redaction tests;
- regression test that existing `/api/v1/code/*` AST endpoints still work.

## Fallback and logging contract

### Non-ready status behavior

| Index status | Query response |
|---|---|
| `missing` | `status=fallback`, reason `code_index_missing`, suggest OV search/read/grep |
| `building` | `status=fallback`, reason `code_index_building`, do not wait or build |
| `stale` | `status=fallback`, reason `code_index_stale`, do not return stale evidence |
| `failed` | `status=fallback`, reason `code_index_failed`, include sanitized summary |
| `incompatible` | `status=fallback`, reason `provider_incompatible`, include provider/version if safe |

### Query failure behavior

- Provider query failure against a previously ready index returns fallback for the current request.
- The service may update `last_error` and mark status `failed` when the failure indicates index/provider unusability.
- Provider stack traces and raw stderr are log-internal only after sanitization; end users receive a short warning.

### Response shape

Common external fields:

```json
{
  "status": "fallback",
  "provider": "codegraph",
  "resource_uri": "viking://resources/example",
  "results": [],
  "fallback": {
    "reason": "code_index_stale",
    "suggested_tools": ["openviking_search", "openviking_read", "openviking_grep"]
  },
  "warnings": [
    "Code graph intelligence is unavailable for this resource; OpenViking search/read fallback is available."
  ]
}
```

### Logging fields

Warning logs and telemetry must include:

- `event=code_intelligence_fallback` or `event=code_index_build_failed`;
- resource URI;
- account ID if available;
- provider;
- provider version/schema if known;
- operation;
- index status;
- sanitized error code and summary;
- request/telemetry ID;
- duration;
- filtered result count when path redaction filters provider output.

Normal warning logs and telemetry must not include raw credentials, tokens, private keys, raw stack traces, source checkout paths, temp paths, OV data-dir workspace paths, or provider-native absolute paths. Use resource URI, resource-relative path, hashes, operation name, and sanitized summaries instead. Any future local-only debug trace with raw paths must be a separate opt-in diagnostic mode and must not feed telemetry, HTTP, MCP, Bot, stable CLI, or persisted user-facing metadata.

## Deferred but non-blocking

- Disk quota, garbage collection, retention, and migration policy are deferred, but the V1 layout must not prevent later cleanup.
- Git URL indexing is deferred.
- User-scoped private resource indexes and fine-grained path ACL are deferred.
- New realtime watcher is deferred; existing resource lifecycle owns stale/rebuild triggers.
- Dedicated `ov code reindex` convenience command is deferred.
- Direct SQLite runtime backend is deferred.
- stale-but-labeled results are deferred.
- Codegraph-backed `references` and `outline` endpoints are deferred from Code Intelligence V1. Existing AST `/api/v1/code/outline|search|expand` remains in scope for compatibility only.

## Implementation readiness

Epic 2 can start after this story because every previous readiness blocker now has a frozen V1 answer:

- workspace materialization: full-copy clean source snapshot under OV data-dir;
- provider backend: Codegraph CLI JSON adapter;
- V1 operation scope: status, symbols, definition, callers, callees, impact; references/outline deferred;
- public schema: `code_intelligence.enabled` and nested provider/wait fields;
- API compatibility: `/api/v1/code-intelligence/*`;
- state machine: explicit statuses/transitions with per-resource lock and atomic metadata;
- path safety: fail-closed mapper plus redaction matrix;
- readonly surface: stable service for Bot/HTTP/MCP/CLI; native exec trusted-local only;
- stale/fallback/logging: non-ready states return fallback and sanitized warning evidence.

## 验证

- 本文件只冻结合同，不实现 production code。
- Story 1.2 验证命令记录在 `_bmad-output/implementation-artifacts/1-2-freeze-v1-integration-contracts.md`。

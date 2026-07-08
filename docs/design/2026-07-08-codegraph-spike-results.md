# Codegraph Workspace Spike Results

日期：2026-07-08
状态：Spike 结论
关联 Story：`_bmad-output/implementation-artifacts/1-1-validate-codegraph-workspace-spike.md`

## 结论

Codegraph 在本机观察可用：`xs-perception` 级 C++ 资源的既有索引能够返回定义、callers、callees、calls、references 等结构化证据，并且 provider 返回的路径是项目根相对路径，适合映射到 `viking://resources/...`。这不是产品环境可用性保证；产品可用性仍必须由后续 provider probe、fixture tests 和部署环境验证证明。

本轮补充了一个 disposable OV-managed workspace spike：在 `_bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace` 下创建最小 C++ source snapshot，执行 `codegraph init`、`codegraph status -j`、`query`、`callers`、`callees` 成功。该证据证明 OV 管理目录中的干净 source snapshot 可以被 Codegraph 初始化和查询；它仍不等同于完整 OpenViking 生命周期实现。

产品实现仍然 blocked。当前证据证明“本机 provider 可观察可用”“一次性 OV-managed source snapshot 可建索引”和“happy path 路径映射模型可行”，但还没有证明 OpenViking 自己创建、锁定、复用、清理 OV-managed Codegraph workspace 的完整生命周期。Epic 2 不应开始，直到 Story 1.2 冻结 workspace materialization、API/config/schema、状态机、redaction tests 和 provider backend 合同，并把 readiness 文档状态更新为 `ready-for-implementation`。

## 本轮范围

- 做 read-only 仓库检查、本地 Codegraph 证据采集，以及一次 disposable artifact workspace 初始化验证。
- 未修改生产代码。
- 已在 `_bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace` 执行 `codegraph init`；采集证据后删除生成的 `.codegraph` 数据库，避免把 provider index DB 作为仓库 artifact 保留。
- 本文档避免记录凭证、token、secret；产品输出也必须避免暴露本地绝对路径。

## 当前 OpenViking 约束

### Resource ingestion / materialization

- `AddResourceRequest` 使用 `ConfigDict(extra="forbid")`，当前 HTTP request schema 不接受未定义的 `code_intelligence` 字段。未来需要显式增加 provider-neutral 字段，而不是塞进未声明顶层字段。
- HTTP `/api/v1/resources` 对直接本机路径调用 `require_remote_resource_source()`；除 `temp_file_id` 流程外，HTTP 只接受远程 URL/Git URL。Codegraph V1 若支持本地目录资源，必须接在服务端已经 materialized 的资源内容之后，而不是暴露本机源路径。
- `temp_file_id` 流程会把上传文件解析为服务端临时本地路径，并在 ingestion 后 cleanup。Codegraph build 不能依赖这个临时路径长期存在。
- `ResourceService.add_resource(..., build_index=True)` 现在表示 vector/semantic indexing，不是 Codegraph indexing。新增 code intelligence enablement 不能复用这个字段语义。
- 当前已 materialized 的 `viking://resources/xs-perception` 保留了源树相对路径，例如 `projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp`，但也包含 OpenViking 生成的 `.abstract.md`、`.overview.md` 等文件。若直接索引 materialized resource，需要过滤 OV 生成文件；更稳妥的是为 Codegraph 创建干净 source snapshot workspace。

### Existing code API compatibility

- 当前 AST code API 已占用 `/api/v1/code/outline`、`/api/v1/code/search`、`/api/v1/code/expand`。
- 这些端点只接受 `viking://` 前缀并通过 OpenViking FS 读取源码；`search` 还受 200 source file cap 约束。
- V1 Codegraph-backed API 应使用 `/api/v1/code-intelligence/*`，不要改变现有 `/api/v1/code/*` 语义。
- 原设计文档中 `/api/v1/code/status|symbols|definition|...` 的示例被本 spike 结论 supersede；后续实现应以 `/api/v1/code-intelligence/*` 为准，除非 Story 1.2 明确改写合同。

### Bot / MCP readonly constraints

- `qa_readonly` 当前只允许 `openviking_search`、`openviking_read`、`openviking_multi_read`、`openviking_list`、`openviking_grep`、`openviking_glob`，并禁用 shell/write/add-resource/memory-commit 等工具。
- Bot `OVFileTool._is_strict_resource_uri()` 已有较严格的 `viking://resources/...` 校验，拒绝 query/fragment、空 segment、`.`、`..`、反斜杠和解码后含 slash 的 segment。未来 Bot code tools 应复用这类校验。
- `openviking_multi_read` 当前描述为无截断完整读取；Codegraph-backed tools 不应继承这个预算，需要独立 snippet/call-chain/impact caps。
- MCP 当前 `code_outline` / `code_search` / `code_expand` 只检查 `uri.startswith("viking://")`，比 Bot resource-only 校验更宽。MCP code intelligence tools 必须收紧到 `viking://resources/...`。

## Codegraph 本地证据

### Provider availability

- `which codegraph`：provider binary 可调用。
- `codegraph --version`：`1.2.0`。
- `codegraph --help` 暴露 `init`、`index`、`sync`、`status`、`query`、`explore`、`node`、`files`、`callers`、`callees`、`impact` 等能力。

### Existing C++ index evidence

在本机 `xs-perception` 源 checkout 的既有 `.codegraph/codegraph.db` 上执行 `codegraph status`：

- Files：1517
- Nodes：34912
- Edges：92876
- DB size：119.97 MB
- Backend：`node:sqlite`，WAL journal
- Languages：`cpp=1386`、`c=63`、`yaml=40`、`python=21`、`javascript=6`、`php=1`
- Nodes by kind：`method=12020`、`function=5014`、`import=9497`、`class=1049` 等

SQLite schema evidence：

- tables：`files`、`nodes`、`edges`、`unresolved_refs`、`schema_versions`、`project_metadata`、FTS tables
- `schema_versions`：版本 `1` 和 `6`
- `project_metadata`：`indexed_with_version=1.2.0`，`indexed_with_extraction_version=24`
- edge counts：`calls=46501`、`contains=33469`、`imports=6000`、`instantiates=3076`、`references=2231`、`extends=1599`
- unresolved refs：7115 条，说明 C++ 结果适合做高质量候选定位，但不能当编译器级真值。

### Query examples

查询符号：`BuildRoadHazardGroundProjectionContext`

Definition evidence：

```text
kind=function
filePath=projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp
startLine=43
endLine=70
```

Callers evidence：

```text
CollectPotholeTriggerRoiStatus
  kind=method
  filePath=projects/e2e_perceptor/src/road_hazard_task/road_hazard_pothole_trigger.cpp
  startLine=229

UnprojectRoadHazardImagePolygonToGround
  kind=function
  filePath=projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp
  startLine=142

BuildGroundProjection
  kind=method
  filePath=projects/e2e_perceptor/src/road_hazard_task/dynamic_animal/animal_3d_measurement_builder.cpp
  startLine=74
```

Callees evidence：

```text
IsValidRoadHazardCameraCalibration
  kind=function
  filePath=projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp
  startLine=22

transpose
  kind=method
  filePath=projects/calibrationtoolv3/upper/algorithm/Matrix3x3.h
  startLine=550

MatToMatx33d
  kind=function
  filePath=projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp
  startLine=9
```

## Disposable OV-managed workspace evidence

Workspace used:

```text
_bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace
```

Source snapshot:

```text
src/spike_projection.cpp
```

Build/init evidence:

```text
codegraph init _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace
Indexed 1 files
6 nodes, 8 edges in 108ms
```

Sanitized `status -j` evidence:

```json
{
  "initialized": true,
  "version": "1.2.0",
  "fileCount": 1,
  "nodeCount": 6,
  "edgeCount": 8,
  "backend": "node-sqlite",
  "languages": ["cpp"],
  "pendingChanges": {"added": 0, "modified": 0, "removed": 0},
  "index": {
    "builtWithVersion": "1.2.0",
    "builtWithExtractionVersion": 24,
    "currentExtractionVersion": 24,
    "reindexRecommended": false
  }
}
```

Definition evidence:

```text
symbol=BuildSpikeProjectionContext
kind=function
filePath=src/spike_projection.cpp
startLine=17
endLine=19
```

Callers evidence:

```text
RunSpikeProjection
  kind=function
  filePath=src/spike_projection.cpp
  startLine=21
```

Callees evidence:

```text
NormalizeSpikeVector
  kind=function
  filePath=src/spike_projection.cpp
  startLine=9
```

Interpretation:

- Codegraph can initialize and query a clean OV-controlled directory snapshot.
- This validates the build/query feasibility of the workspace pattern, not the future production lifecycle service.
- Product code must still implement build locks, atomic metadata, cleanup, stale transitions, error handling, and external path redaction.

## Workspace / reuse outcome

- Reuse outcome：既有源 checkout `.codegraph` 可复用读取，`codegraph status` 报告 index up to date，definition/callers/callees 查询成功。
- OV materialized resource evidence：本机存在 `viking://resources/xs-perception` 对应的 materialized tree，样例源码相对路径与 provider `filePath` 一致；`diff -q` 对样例源码无差异。
- OV-managed disposable build outcome：最小 C++ snapshot 在 OV-controlled artifact workspace 中 `codegraph init` 成功，并能 query/callers/callees。
- Unindexed materialized resource behavior：对当前 OV materialized resource 直接运行 `timeout 5s codegraph status <ov-materialized-xs-perception>` 无输出并以 `124` 超时退出。产品层不能依赖 query-time lazy build 或未受控 status probe；必须由 `CodeIndexService` 显式 build、写 metadata，并由 query 层只读取 `ready` index。
- 当前 OV materialized resource 下未发现 `.codegraph`。V1 仍应把 Codegraph index 放在 `<ov-data-dir>/code_indexes/<account>/<resource>/...`，不要混用用户源 checkout `.codegraph`。

## Path mapping findings

可行映射：

```text
provider filePath:
  projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp

resource-relative path:
  projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp

user-visible URI:
  viking://resources/xs-perception/projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp
```

V1 mapping contract：

1. Provider path 必须先 canonicalize 到 workspace-relative path。
2. workspace-relative path 必须能映射到 imported resource relative path。
3. 只输出 `viking://resources/...`、relative path、line ranges 和受预算限制的 snippet。
4. 任一映射步骤失败时 fail closed：过滤该 result，不返回内部路径。

必须过滤的 path shapes：

- 任意绝对本机路径，例如源 checkout、OV data-dir workspace、临时 upload/work dir。
- `..`、空 path segment、反斜杠、query/fragment、解码后含 slash 的 URI segment。
- workspace 外路径或 symlink escape。
- provider 返回的 `.codegraph/**`、OpenViking 内部 `.abstract.md` / `.overview.md`、临时 upload 文件、内部 metadata。
- 裸 provider-native output，除 trusted-local `ov codegraph exec` 外不得直接给 Bot/HTTP/MCP。

Path-shape evidence table:

| Provider path shape | Status in this spike | Required V1 behavior |
|---|---|---|
| `src/spike_projection.cpp` | Verified in disposable workspace | Map to resource-relative path and `viking://resources/...` URI |
| `projects/.../road_hazard_projection_utils.cpp` | Observed in existing `xs-perception` index and matching materialized source | Map when canonicalized under the selected resource workspace |
| absolute local source path | Not returned by tested Codegraph JSON for symbol results; redaction still required | Filter or sanitize before any product response |
| OV data-dir workspace absolute path | Present in `status -j` internal fields; not safe for product response | Internal only; never return from Bot/HTTP/MCP/stable CLI JSON |
| temp upload/work dir path | Not provider-tested | Filter fail-closed |
| `..`, empty segment, backslash, query/fragment, decoded slash | Not provider-tested | Reject or filter fail-closed |
| symlink escape or workspace-outside path | Not provider-tested | Canonicalize and filter fail-closed |
| `.codegraph/**`, `.abstract.md`, `.overview.md`, metadata | Not provider-tested | Exclude from snapshot or filter from results |

## Blockers before Epic 2

1. **Workspace materialization 未冻结**：full copy、hardlink/reflink、VikingFS materialization 三者必须选定。基于本轮证据，推荐 V1 先用 full copy 或 reflink/copy fallback 生成干净 source snapshot，避免索引 OV 生成的摘要文件。
2. **Enablement schema 未冻结**：`AddResourceRequest` forbid-extra，需要明确 `code_intelligence.enabled` / provider / wait behavior 的 request、CLI、config schema。
3. **Provider backend 未冻结**：CLI JSON 输出足够做 spike；V1 需要决定直接 SQLite read 还是调用 CLI。若使用 SQLite，schema/probe/fixture tests 必须锁在 provider adapter 内。
4. **State machine 未实现合同**：需要 build lock、atomic metadata write、`missing/building/ready/stale/failed/incompatible` 转换、failure cleanup、重复导入行为。
5. **API namespace 已有冲突**：V1 应使用 `/api/v1/code-intelligence/*`，不要复用 `/api/v1/code/*`。
6. **Readonly tool security 未冻结**：Bot/MCP code tools 必须只接受 `viking://resources/...`，禁止 shell/write/raw native exec，默认预算独立于 `openviking_multi_read`。
7. **Redaction test matrix 缺失**：必须覆盖 `/home/...`、OV data-dir workspace、temp upload、workspace 外路径和 unmapped provider path。
8. **Stale behavior 未冻结**：V1 推荐 stale 时 warning + fallback，不返回未标记的 stale evidence。

## Non-binding contract recommendations for Story 1.2

The following are recommendations, not frozen decisions. They become implementation contracts only after Story 1.2 records final decisions and `_bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md` is updated from `blocked-for-product-implementation` to `ready-for-implementation`.

- Public flag：`code_intelligence.enabled`，provider 默认为 `codegraph`。
- Stable API namespace：`/api/v1/code-intelligence/*`。
- Product surfaces：Bot/HTTP/MCP/普通 CLI 只调用稳定 `CodeIntelligenceService`；trusted local CLI 可提供 `ov codegraph workspace/exec`。
- Workspace ownership：OV data-dir owned workspace + internal `.codegraph` + metadata；不要读取或暴露用户源 checkout `.codegraph`。
- Provider evidence fields：provider name/version、schema version、capabilities、status、last_error summary、built_at/checked_at。
- Query rule：query never builds index；非 `ready` 状态返回 fallback/status。

## Epic 2 recommendation

Epic 2 现在不能开始。Codegraph provider 在本机可观察可用，路径映射 happy path 可行，disposable OV-controlled source snapshot 可以初始化和查询；但 OV-managed workspace build/reuse lifecycle 仍没有产品合同和生产级验证。Epic 2 的启动条件是：Story 1.1 done、Story 1.2 done、readiness 文档状态更新为 `ready-for-implementation`。

## 验证证据

- `codegraph --version` -> `1.2.0`
- `codegraph init _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace` -> Indexed 1 files, 6 nodes, 8 edges in 108ms
- `codegraph status -j _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace` -> initialized true, version 1.2.0, fileCount 1, nodeCount 6, edgeCount 8
- `codegraph query -p _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace -j BuildSpikeProjectionContext` -> `src/spike_projection.cpp` definition evidence
- `codegraph callers -p _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace -j BuildSpikeProjectionContext` -> `RunSpikeProjection`
- `codegraph callees -p _bmad-output/implementation-artifacts/codegraph-spike-workspace/workspace -j BuildSpikeProjectionContext` -> `NormalizeSpikeVector`
- `codegraph status <xs-perception-source-checkout>` -> index up to date，1517 files / 34912 nodes / 92876 edges
- `sqlite3 <xs-perception-codegraph-db> '.tables'` -> 包含 `files`、`nodes`、`edges`、`schema_versions`、`project_metadata`
- `sqlite3 <xs-perception-codegraph-db> SELECT key,value FROM project_metadata` -> `indexed_with_version=1.2.0`、`indexed_with_extraction_version=24`
- `codegraph query -j BuildRoadHazardGroundProjectionContext` -> definition path/line evidence
- `codegraph callers -j BuildRoadHazardGroundProjectionContext` -> 3 callers
- `codegraph callees -j BuildRoadHazardGroundProjectionContext` -> 3 callees
- `diff -q <source-file> <ov-materialized-resource-file>` -> no output，样例源码一致
- `find <ov-materialized-resource> -maxdepth 3 -type d -name .codegraph` -> no output
- `timeout 5s codegraph status <ov-materialized-resource>` -> exit `124`，无输出

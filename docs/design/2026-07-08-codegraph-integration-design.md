# OpenViking Codegraph 集成设计与实施计划

**日期**：2026-07-08
**状态**：设计草案
**范围**：在 OpenViking 中引入面向代码仓库的结构化代码智能能力，首个后端使用 Codegraph。

---

## 背景

OpenViking 当前可以把代码目录作为 `viking://resources/...` 导入，并通过摘要、向量检索、`grep`、`read`、现有 AST `code_outline/code_search/code_expand` 等能力辅助问答。但对 `xs-perception` 这类主 C++、多模块、大量符号和跨文件调用关系的仓库，仅靠 `AST + LLM summary` 不够：

- 模块总结、函数调用链、定义定位、影响面分析、调试排障需要符号图谱。
- 用户可以接受导入慢，但不能接受查询时临时建索引导致首问慢。
- Codegraph 已经能索引 C++ 函数、方法、include、calls、references 等关系，适合作为 OpenViking 代码智能后端。

本设计不把能力限定在 Bot，而是在 OpenViking 内新增统一的 **Code Intelligence** 能力层，使 Bot、CLI、HTTP API、MCP/Agent 调用都能复用。

---

## 目标

1. `add_resource` 导入本地代码目录时，为该 resource 建立 OV 管理的 Codegraph 索引。
2. 查询阶段不建索引；只使用 `ready` 的索引，保证代码问题查询快速。
3. Codegraph 失败不导致 resource 导入失败，但必须返回用户可见提示，并写 warning 日志。
4. Bot/CLI/MCP/HTTP 共用同一套代码智能服务，不把逻辑写死在 Bot 工具中。
5. Codegraph 升级时，OV 通过 provider/adapter/version probe 兼容，无法兼容时降级到 OV search/read。
6. 不泄露原始本地路径；用户可见结果只暴露 `viking://resources/...`、相对路径、行号和受限片段。

---

## 非目标

第一版不做：

- Git URL 导入时建 Codegraph 索引。
- `viking://user/{user_id}/resources/...` 私有资源索引。
- 细粒度 path ACL。
- 新的实时 watcher；复用 OV 既有 watch/reindex 触发点。
- 重写 Codegraph 的建图引擎。
- 在 OV 中逐个复刻 Codegraph 所有命令。

---

## 关键结论

### 1. 使用 OV 内部专属 Codegraph 索引

不要混用用户本地仓库已有的 `.codegraph/`。导入时在 OV 数据目录中为 resource 建立专属代码索引工作区：

```text
<ov-data-dir>/code_indexes/
  <account_id>/
    <resource_id_or_hash>/
      workspace/          # OV 管理的代码快照或 materialized workspace
      .codegraph/         # Codegraph 索引
      metadata.json
```

这样有几个好处：

- 查询不会依赖用户原始仓库还在不在。
- 输出路径可控，不会泄露 `/home/...` 原始路径。
- 多用户共享 `viking://resources/...` 时共享同一份索引。
- 可以跟随 OV resource 生命周期删除、重建、迁移。

代价是会多占用磁盘。第一版可以只对显式启用 Codegraph 的代码 resource 建索引，并沿用 add-resource exclude 规则避开 build、output、model、thirdparty 等目录。

### 2. 保留 Codegraph 原生命令，但稳定能力走 OV API

长期可靠的做法不是“OV 包装 Codegraph 每个命令”，也不是“所有地方直接调用 Codegraph CLI”。建议分两层：

- **稳定层**：OV 定义 `CodeIntelligenceService` 和有限稳定操作，例如 `symbol_search`、`definition`、`callers`、`callees`、`references`、`file_outline`、`impact`。Bot、MCP、HTTP、常规 CLI 使用这一层。
- **原生层**：本地/管理员/高级 CLI 提供 `ov codegraph workspace/status/exec` 一类能力，让用户在 OV 管理的 workspace 中使用 Codegraph 原生命令。

示例：

```bash
ov code status viking://resources/xs-perception
ov code callers viking://resources/xs-perception --symbol BuildRoadHazardGroundProjectionContext
ov codegraph workspace viking://resources/xs-perception
ov codegraph exec viking://resources/xs-perception -- <codegraph-native-args>
```

稳定层保证 Bot 和 Agent 不受 Codegraph CLI 输出变动影响；原生层保证高级用户仍能使用 Codegraph 已有能力。

### 3. 查询失败必须降级

如果 Codegraph schema 不兼容、索引损坏、adapter 报错或 provider 不可用：

- 本轮请求降级到 OV `search/read/grep`。
- 用户回复中明确提示：代码图谱暂不可用，已退回 OpenViking 搜索。
- 服务端写 warning 日志，包含 resource URI、provider、schema/version、错误摘要和 request/telemetry id。
- telemetry/observer 暴露 code index 状态，方便管理员定位。

---

## 架构

```text
add_resource(local code dir)
  -> ResourceService / ResourceProcessor
  -> normal OV parse + semantic + embedding
  -> CodeIndexService.build(resource_uri, source_snapshot)
       -> materialize workspace under OV data dir
       -> run/probe Codegraph
       -> write metadata/status
  -> result includes code_index status

query from Bot / CLI / MCP / HTTP
  -> QueryRouter or explicit code command
  -> CodeIntelligenceService
  -> CodegraphProvider
  -> result path mapping:
       codegraph relative file path
       -> viking://resources/... file URI
       -> optional OV read for snippets
  -> answer combines code evidence + OV resource evidence
```

### 代码层建议

```text
openviking/codeint/
  __init__.py
  models.py              # request/result/status models
  service.py             # CodeIntelligenceService
  index_service.py       # CodeIndexService
  path_mapping.py        # workspace path <-> viking URI
  providers/
    base.py              # CodeIntelligenceProvider protocol
    codegraph.py         # Codegraph provider/adapter

openviking/server/routers/code_intelligence.py
openviking/service/resource_service.py        # add_resource lifecycle hook
bot/vikingbot/agent/tools/ov_code.py          # Bot tool, calls OV API/service
openviking_cli/...                            # ov code / ov codegraph commands
```

---

## Resource 与索引元数据

`metadata.json` 或等价持久化记录建议包含：

```json
{
  "resource_uri": "viking://resources/xs-perception",
  "account_id": "default",
  "provider": "codegraph",
  "provider_version": "x.y.z",
  "schema_version": "n",
  "status": "ready",
  "workspace_path": "<ov-data-dir>/code_indexes/.../workspace",
  "index_path": "<ov-data-dir>/code_indexes/.../.codegraph",
  "source_kind": "local_directory",
  "source_fingerprint": "sha256-or-tree-hash",
  "resource_revision": "optional",
  "built_at": "2026-07-08T00:00:00Z",
  "last_checked_at": "2026-07-08T00:00:00Z",
  "last_error": null
}
```

状态枚举：

```text
missing       # 未启用或尚未创建
building      # 正在构建，查询不等待
ready         # 可用于查询
stale         # resource/source 已变化，需要重建
failed        # 构建失败，但 resource 仍可用
incompatible  # provider/schema 不兼容
```

---

## add_resource 生命周期

第一版建议：

1. 仅对本地目录 resource 支持 Codegraph。
2. 通过配置或参数启用：

```json
{
  "code_intelligence": {
    "enabled": true,
    "provider": "codegraph",
    "build_on_add_resource": true,
    "store": "ov_data_dir"
  }
}
```

3. `add_resource` 原有导入流程仍是主流程。
4. Codegraph 构建失败不使 resource 导入失败，但返回 warning：

```json
{
  "status": "ok",
  "uri": "viking://resources/xs-perception",
  "warnings": [
    "Codegraph index failed; resource imported and OV search/read remain available."
  ],
  "code_index": {
    "provider": "codegraph",
    "status": "failed",
    "last_error": "..."
  }
}
```

5. 如果请求使用 `wait=true` 且 Codegraph build 启用，`wait` 应等待：
   - OV resource/semantic/embedding 完成；
   - Codegraph index 到达 `ready` 或 `failed`。

6. 如果 `wait=false`，请求可先返回任务，但后续代码智能查询不能触发临时索引；只能返回 `building` 提示或降级。

---

## 查询 API

建议第一版提供以下稳定能力：

```text
GET/POST /api/v1/code/status
POST     /api/v1/code/symbols
POST     /api/v1/code/definition
POST     /api/v1/code/callers
POST     /api/v1/code/callees
POST     /api/v1/code/references
POST     /api/v1/code/outline
```

请求示例：

```json
{
  "resource_uri": "viking://resources/xs-perception",
  "symbol": "BuildRoadHazardGroundProjectionContext",
  "limit": 30,
  "include_snippets": true,
  "max_snippet_lines": 120
}
```

返回示例：

```json
{
  "status": "ok",
  "provider": "codegraph",
  "resource_uri": "viking://resources/xs-perception",
  "results": [
    {
      "kind": "function",
      "name": "BuildRoadHazardGroundProjectionContext",
      "uri": "viking://resources/xs-perception/projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp",
      "relative_path": "projects/e2e_perceptor/src/road_hazard_task/utils/road_hazard_projection_utils.cpp",
      "start_line": 43,
      "end_line": 70,
      "snippet": "..."
    }
  ],
  "fallback": null,
  "warnings": []
}
```

---

## Bot 路由

Bot 不直接暴露裸 Codegraph。Bot 调用 OV code intelligence 工具：

```text
openviking_code_status
openviking_code_symbols
openviking_code_definition
openviking_code_callers
openviking_code_callees
openviking_code_references
```

路由策略：

- 明确代码结构问题：走 code intelligence。
- 文档/知识/设计背景：走 OV search/read。
- “整体理解某模块”：走 hybrid，先 OV search 找语义范围，再 code intelligence 找符号证据。
- Codegraph 不可用：用户可见提示 + 降级到 OV search/read。

`qa_readonly` allowlist 需要加入这些只读 code tools。它们仍必须做 strict resource URI 校验。

---

## 结果预算与安全

现有 Bot `openviking_multi_read` 对 resource 可完整读取。Codegraph-backed 工具不应继承“无限展开”语义，默认应更克制：

- 单个 symbol snippet 最多 `120` 行。
- 一次调用链最多 `30` 个节点。
- 一次影响面最多 `50` 个符号/文件。
- 单次工具输出默认不超过 `20k-40k chars`。
- 结果只允许返回 `viking://resources/...`、相对路径和行号。
- 未能映射回 resource URI 的 Codegraph 结果必须丢弃或标记为 internal filtered，不返回本地路径。

---

## Codegraph 升级兼容

Codegraph 后续升级不可避免。OV 不应把当前 schema 假设散落到 Bot、CLI、prompt 或业务逻辑里。

建议：

1. `CodegraphProvider.probe()` 启动或查询前检查：
   - binary/command 是否存在；
   - provider version；
   - index schema version；
   - 必要表/字段/命令是否可用。
2. provider 返回标准能力集：

```json
{
  "provider": "codegraph",
  "version": "x.y.z",
  "schema_version": "n",
  "capabilities": ["symbols", "definition", "callers", "callees", "references"]
}
```

3. 不兼容时标记 `incompatible`，并降级 OV search/read。
4. 如果需要支持多个 Codegraph 版本，在 provider adapter 内分版本实现，不改变上层 API。

---

## CLI 与原生 Codegraph 命令

用户提出“不希望 OV 把 Codegraph 已有命令都再套一层”。这个方向是对的，但需要边界。

推荐：

- 常规用户和 Agent 使用 `ov code ...` 稳定命令。
- 高级用户使用 `ov codegraph ...` 进入或调用 OV 管理的 Codegraph workspace。

示例：

```bash
ov code status viking://resources/xs-perception
ov code callers viking://resources/xs-perception --symbol Foo

ov codegraph workspace viking://resources/xs-perception
ov codegraph exec viking://resources/xs-perception -- callers Foo
```

`ov codegraph exec` 是“原生能力通道”，输出可标记为 best-effort，不作为 Bot/HTTP 稳定契约。这样既保留 Codegraph 原生命令，又不把长期产品能力绑死在 CLI 输出格式上。

---

## 实施计划

### Phase 0：设计与 spike

- 确认 Codegraph 当前 CLI/DB/schema 能力。
- 在 `xs-perception` 上验证：
  - OV 数据目录 workspace 中建索引；
  - 索引结果能映射回 `viking://resources/...`；
  - callers/callees/definition 查询延迟；
  - Codegraph 失败时 fallback 行为。

### Phase 1：索引生命周期

- 新增 `CodeIndexService`。
- 新增 index metadata/status 存储。
- `add_resource` 对本地目录可选触发 Codegraph build。
- `wait=true` 等待 Codegraph `ready/failed`。
- 导入成功但 Codegraph 失败时返回 warning。

### Phase 2：稳定代码智能 API

- 新增 `CodeIntelligenceService`。
- 新增 `CodeIntelligenceProvider` 协议。
- 实现 `CodegraphProvider`。
- 提供 HTTP API 与 service-level 单元测试。
- 强制 path mapping 与本地路径脱敏。

### Phase 3：CLI 与 MCP

- 新增 `ov code status/symbols/definition/callers/callees/references/outline`。
- 新增 `ov codegraph workspace/exec` 高级通道。
- MCP 暴露稳定 code tools，不暴露裸本地路径。

### Phase 4：Bot 集成

- `qa_readonly` allowlist 加入只读 code tools。
- Bot QueryRouter 增加硬规则 + LLM structured route。
- hybrid 问题融合 OV search/read 与 code evidence。
- Codegraph 失败时用户可见降级提示。

### Phase 5：长期维护

- provider version/schema probe。
- observer/telemetry code index 面板。
- reindex/watch 触发 Codegraph 重建。
- 后续扩展 user-scoped resources、Git URL、path ACL。

---

## 风险与缓解

| 风险 | 缓解 |
|---|---|
| Codegraph schema/CLI 变化 | provider adapter + probe + fallback |
| 查询泄露本地路径 | 仅返回 `viking://resources` URI；未映射结果过滤 |
| 索引过期 | metadata 中记录 source/resource revision；stale 时降级或提示 |
| 导入耗时过长 | 明确这是启用 Codegraph 的成本；`wait=true` 等待 ready/failed |
| 磁盘占用过大 | 只对显式代码 resource 建索引；沿用 exclude；后续支持清理命令 |
| Bot 滥用大段源码 | code tools 独立预算，不沿用 multi_read 无截断行为 |
| OV 被 Codegraph 绑死 | 命名为 Code Intelligence；Codegraph 只是 provider |

---

## 待确认问题

1. Codegraph build 的触发参数名称：`codegraph=true` 还是 `code_intelligence=true`。
2. OV 数据目录 workspace 是否使用完整复制、硬链接、reflink，还是从 VikingFS materialize。
3. `ov codegraph exec` 是否只允许本地 trusted CLI 使用，HTTP/Bot 是否永不暴露。
4. Codegraph failure warning 是否需要写入 resource metadata，供 Studio 展示。
5. 是否需要新增 `ov code reindex`，还是完全复用现有 resource reindex/watch。

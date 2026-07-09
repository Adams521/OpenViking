---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 4.3: Add MCP Readonly Code Tools

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为使用 OpenViking MCP 的 agent，
我希望通过只读 MCP code intelligence tools 查询 status、symbols、definition、callers、callees 和 impact，
以便安全消费已有 Code Intelligence V1 stable service/HTTP 合同中的结构化代码证据，而不暴露 Codegraph-native 输出、本机路径或任何写入能力。

## Acceptance Criteria

1. 已有 OpenViking MCP endpoint 挂载在 `/mcp`；实现 Story 4.3 后，只新增 6 个 readonly Code Intelligence MCP tools：`code_status`、`code_symbols`、`code_definition`、`code_callers`、`code_callees`、`code_impact`。
2. 任一新 code intelligence tool 收到 `resource_uri` 时，只接受严格 `viking://resources/...` resource scope；本地路径、HTTP URL、裸 `viking://`、`viking://user/...`、带 query/fragment 的 URI、encoded slash 绕过、空值和非字符串值都必须在调用 service 前被拒绝。
3. 工具参数校验必须与 `/api/v1/code-intelligence/*` 保持同义：`code_symbols` 需要非空 `query`；`code_definition|code_callers|code_callees|code_impact` 需要非空 `symbol`；可选 `kind`、`limit`、`depth`、`include_snippets` 使用同一边界和语义。
4. 对有效请求，新 MCP code tool 复用现有 `CodeIntelligenceService` stable contract，经 `CodeOperationRequest` 和 service method 或等价内部 wrapper 调用；不得调用 Codegraph CLI、解析 provider-native JSON、读取 `.codegraph`，也不得做 HTTP loopback，除非当前代码约束证明 loopback 更安全且有测试说明。
5. 当 code index 为 `missing`、`building`、`stale`、`failed`、`incompatible` 或 provider query failed 时，MCP tool 将 service `status=fallback` 作为已处理只读输出返回，保留安全 fallback/warning 字段；不得 build、wait、reindex、mark stale、修改 metadata 或输出 provider internals。
6. 当 provider output 包含路径或 metadata 时，MCP 返回的用户可见文本和任何 structured payload 均不得包含 local absolute path、OV data-dir path、temp upload path、source checkout path、`.codegraph`、`metadata.json`、`build.lock`、raw stdout/stderr、stack trace、workspace/index path 或 unmapped provider path。
7. MCP client 通过 `tools/list` 发现工具时，新工具的 name、description、input schema 和可选 tool annotations 必须准确表达 readonly、closed-domain 意图。annotations 只是提示；只读安全必须由代码强制执行。
8. Story 4.3 完成后，既有 MCP tools 保持兼容：`find`、`search`、`read`、`list`、`recall`、`remember`、`add_resource`、`list_watches`、`cancel_watch`、`grep`、`glob`、`forget`，以及既有 AST code tools `code_outline|code_search|code_expand`。
9. Story 4.3 范围严格限定为 MCP readonly code tools；不得新增 Vikingbot tools/router、Bot `qa_readonly` allowlist、stable `ov code` 或 native `ov codegraph` 功能、telemetry/admin status、reindex/stale lifecycle、provider compatibility suite、Codegraph-backed `references` 或 Codegraph-backed `outline`。
10. 验证完成后，focused MCP tool/unit tests、相关 Code Intelligence API/service/path safety regressions 和 `git diff --check` 必须通过。

## Tasks / Subtasks

- [x] 新增 MCP readonly code tool surface（AC: 1, 7, 8, 9）
  - [x] 在 `openviking/server/mcp_endpoint.py` 增加 6 个 `@mcp.tool(...)` 函数：`code_status`、`code_symbols`、`code_definition`、`code_callers`、`code_callees`、`code_impact`。
  - [x] 保持既有 AST MCP tools `code_outline`、`code_search`、`code_expand` 不变；不得把这些名称改造成 Code Intelligence V1 工具。
  - [x] 只为新增工具更新 `mcp_lifespan()` 中的 MCP ready log/tool count；不要改动无关 endpoint 或 app route。
  - [x] 如果当前测试环境的 MCP SDK 支持 tool annotations，使用 `ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)` 或等价 API；不得依赖 annotations 执行安全边界。
- [x] 连接到现有 Code Intelligence stable contract（AC: 3, 4, 5）
  - [x] 使用 `get_service().code_intelligence` 和 `_get_ctx()`，确保 account/user context 与其他 MCP tools 一致。
  - [x] `code_status` 调用与 HTTP `/api/v1/code-intelligence/status` 等价的 readiness/status 路径。
  - [x] operation tools 构造 `CodeOperationRequest`，字段包括 `operation`、严格 `resource_uri`、`account_id=ctx.account_id`、`query` 或 `symbol`、可选 `kind`、`limit`、`depth`、`include_snippets`。
  - [x] 如果直接调用同步 service 会阻塞 event loop，使用与 server route 相同的 async boundary，例如 `fastapi.concurrency.run_in_threadpool`。
  - [x] 不调用 `codegraph`，不读取 `.codegraph`，不解析 provider-native JSON，不检查 `workspace_path` 或 `index_path`，除非该字段已在 service-safe DTO 中出现。
- [x] 强制严格输入边界（AC: 2, 3, 6）
  - [x] 使用 `openviking.codeint.validate_strict_resource_uri`，不要只用 `_require_viking_uri`，因为后者只检查 `viking://` 前缀。
  - [x] 对用户可修正的无效参数返回当前 endpoint 风格的简洁 MCP tool error text，例如 `Error: ...`，不得包含 stack trace。
  - [x] 尽量镜像 HTTP 边界：symbols limit 最大 100、definition limit 最大 50、callers/callees/impact limit 最大采用 `CodeEvidenceBudgetPolicy().max_call_chain_nodes` 或 `max_impact_nodes`，depth 最大 10。
  - [x] 拒绝不属于本 story 的 operation 概念：`references`、`outline`、`workspace`、`exec`、`reindex`、`build`、`wait` 和 provider-specific flags。
- [x] 格式化安全 MCP 输出（AC: 5, 6, 7）
  - [x] 返回确定性的文本表示，包含 operation/status、resource URI、index status、fallback mode/reason、安全 warnings、filtered count、node count、edge count 和安全 evidence rows。
  - [x] evidence rows 只允许包含 `name`、`qualified_name`、`kind`、`language`、`viking://resources/...` URI、`relative_path`、line range、bounded `snippet`、safe score 和 safe edge summaries。
  - [x] 如果当前 FastMCP 版本中 structured content 很容易接入，structured payload 应镜像 service-safe DTO，同时保留 compact text fallback 兼容旧客户端。
  - [x] 不返回会暗示 Vikingbot routing 或 Bot allowlist 的具体 fallback tool names；使用 service fallback mode/reason，例如 `openviking_search_read`。
- [x] 保持 surface 边界（AC: 8, 9）
  - [x] 不修改 `openviking/server/routers/code_intelligence.py`、`openviking/codeint/service.py`、`openviking/codeint/path_mapping.py`、provider parsers、Rust CLI 文件或 Vikingbot 代码，除非 focused test 证明现有 helper bug 阻塞 MCP consumption。若发生这种情况，先停下并重新定界。
  - [x] 不添加 Codegraph native `workspace|exec` 或任何 raw provider command 的 MCP tool。
  - [x] 不添加 `references` 或 `outline`；既有 AST `/api/v1/code/outline|search|expand` 与 MCP `code_outline|code_search|code_expand` 保持独立兼容 surface。
- [x] 增加 focused validation（AC: 1, 2, 3, 5, 6, 7, 8, 10）
  - [x] 为 6 个新 MCP tools 增加直接 async unit tests，优先新建 `tests/server/test_mcp_endpoint_code_intelligence.py`，避免与 AST code tool coverage 混淆。
  - [x] 覆盖 invalid URI：local path、HTTP URL、裸 `viking://`、`viking://user/...`、query/fragment URI、encoded slash、非字符串和空值。
  - [x] 覆盖 required `query`/`symbol`、limit/depth bounds、`include_snippets=False`、以及 `_mcp_ctx` 中 account 的传递。
  - [x] 使用 fake `service.code_intelligence` 断言每个 tool 构造正确 `CodeOperationRequest`，且不直接调用 provider/native code。
  - [x] 覆盖 `missing|building|stale|failed|incompatible|provider_query_failed` fallback 输出，确保它是 handled response，而不是 protocol/server failure。
  - [x] 增加 redaction tests，断言文本和任何 structured payload 都不含 `/home/`、`/tmp/openviking-upload`、`/var/lib/openviking`、`.codegraph`、`active/workspace`、`metadata.json`、`build.lock`、`workspace_path`、`index_path`、`stderr`、`stdout`、`Traceback`。
  - [x] 尽量增加 registration/discovery coverage，证明 `tools/list` 包含 6 个新 tools，且不包含 `references`、`outline`、`workspace`、`exec`、`reindex` 或 raw native command tools。

## Dev Notes

### Scope Boundary

- Story 4.3 只负责 MCP readonly consumption of the already implemented Code Intelligence V1 stable contract。
- 范围内：
  - `status`、`symbols`、`definition`、`callers`、`callees`、`impact` 6 个 MCP tools；
  - 严格 `viking://resources/...` 校验；
  - service-backed readonly execution 和安全输出格式；
  - focused MCP tests 与 safety regressions。
- 范围外：
  - Vikingbot code tools/router 和 Bot `qa_readonly` allowlist changes（Story 4.4）；
  - stable `ov code` 或 native `ov codegraph` CLI additions（Story 4.1/4.2 已完成）；
  - telemetry/admin status、reindex/stale lifecycle、provider compatibility suite（Epic 5）；
  - Codegraph-backed `references` 与 `outline`；
  - raw native Codegraph execution over MCP；
  - lifecycle mutation、indexing、rebuild、wait、stale marking 或 metadata writes。

### MCP Tool Contract For This Story

工具名称和请求形状：

```text
code_status(resource_uri: str)
code_symbols(resource_uri: str, query: str, kind: str | None = None, limit: int | None = None, include_snippets: bool = True)
code_definition(resource_uri: str, symbol: str, kind: str | None = None, limit: int | None = None, include_snippets: bool = True)
code_callers(resource_uri: str, symbol: str, kind: str | None = None, limit: int | None = None, depth: int | None = None, include_snippets: bool = True)
code_callees(resource_uri: str, symbol: str, kind: str | None = None, limit: int | None = None, depth: int | None = None, include_snippets: bool = True)
code_impact(resource_uri: str, symbol: str, kind: str | None = None, limit: int | None = None, depth: int | None = None, include_snippets: bool = True)
```

必要行为：

- 所有工具只接受 `viking://resources/...` 下的 strict resource root/scope URI。
- `code_status` 是只读 readiness/status lookup，不调用 provider query methods。
- operation tools 通过 `CodeIntelligenceService` 调用 exactly one stable service operation。
- handled fallback 是带 warning/fallback 字段的成功 tool response，不是 crash。
- 工具文本应足够简洁，不能诱导大段源码倾倒。service 已经执行预算；MCP formatter 不得通过额外读文件绕过预算。

### Current MCP Endpoint State

- `openviking/server/mcp_endpoint.py` 是现有 streamable HTTP MCP endpoint，挂载在 `/mcp`。
- 当前 endpoint 已使用 `FastMCP`，并通过 `@mcp.tool()` 注册 tools。
- 当前 MCP identity 存在 `_mcp_ctx`；tools 直接调用 `_get_ctx()` 和 `get_service()`。
- 现有 tools 包含 semantic/search/read/resource/memory/watch utilities，以及 AST source navigation：
  - `code_outline(uri)`：读取一个 `viking://` 文件并渲染 AST-like outline；
  - `code_search(query, uri)`：在 `viking://` scope 下扫描最多 200 个 source files；
  - `code_expand(uri, symbol)`：读取一个文件并返回 named symbol body。
- `_require_viking_uri(...)` 当前接受任意 `viking://` 前缀；Code Intelligence V1 必须改用 `validate_strict_resource_uri(...)`。
- `mcp_lifespan()` 目前记录 hard-coded tool count/list。新增 tools 时只更新该 log string。
- `openviking/server/app.py` 已经挂载 `/mcp`；本 story 不应需要 app route changes。

### Current Code Intelligence State

- `openviking/codeint/models.py` 定义 strict lifecycle/status models：
  - `CodeIndexStatus`：`missing`、`building`、`ready`、`stale`、`failed`、`incompatible`；
  - `ExternalCodeIndexStatus` 是供 HTTP、MCP、Bot、stable CLI 使用的 allowlist DTO；
  - internal `workspace_path` 和 `index_path` 只允许存在于 `InternalCodeIndexMetadata`。
- `openviking/codeint/service.py` 定义：
  - `CodeOperation`：`symbols`、`definition`、`callers`、`callees`、`impact`；
  - `CodeOperationRequest` strict provider-neutral fields；
  - `CodeOperationResult`，包含 safe nodes、edges、fallback、warnings、filtered count、readiness 和 provider metadata；
  - 非 ready 状态返回 `CodeOperationStatus.FALLBACK`，不调用 provider；
  - provider query failure 返回 handled fallback 和 sanitized `provider_query_failed`。
- `openviking/codeint/path_mapping.py` 负责 strict resource URI validation、映射到 `viking://resources/...` 和预算控制。不要在 MCP 里重写 path mapping。
- `openviking/server/routers/code_intelligence.py` 已经暴露 `/api/v1/code-intelligence/status|symbols|definition|callers|callees|impact` 并做 strict HTTP request validation。MCP 应镜像该合同，不应发明另一套语义。

### Current Code Files To Touch

- `openviking/server/mcp_endpoint.py`
  - 当前状态：MCP server、identity middleware、tool registration、existing AST code tools 和 `/mcp` app factory。
  - Story change：新增 6 个 readonly Code Intelligence MCP tools；如需要，增加小型 request/result formatting helpers；通过 `openviking.codeint` 做 strict URI validation；添加可选 tool annotations；更新 readiness log。
  - 保持：authentication/identity middleware、resource/memory/write tool behavior、existing AST code tools、add-resource upload flow、watch tools、app factory 和 transport security settings。
- `tests/server/test_mcp_endpoint_code_intelligence.py` 或 `tests/server/test_mcp_endpoint_code.py`
  - 当前状态：`test_mcp_endpoint_code.py` 只覆盖 AST code tools。
  - Story change：优先新建 focused test file 覆盖 Code Intelligence MCP tools，避免 AST code navigation 与 provider-backed Code Intelligence 混淆。
- `tests/server/test_mcp_endpoint.py`
  - 当前状态：覆盖 existing MCP general tools 和 `/mcp` route registration。
  - Story change：只有 shared fixtures 或 discovery/registration tests 放这里时才修改。
- `docs/en/guides/06-mcp-integration.md` 和 `docs/zh/guides/06-mcp-integration.md`
  - 当前状态：用户侧 MCP tool list 已记录 existing tools。
  - Story change：可选，仅当实现团队认定 docs 属于 MCP surface completion 时，添加精确新 tool rows。不要借 docs work 扩大范围。

### Implementation Guardrails

- 复用现有 `mcp` dependency 和 `FastMCP`；不要新增依赖。
- Python tests 使用 project environment 命令，如 `uv run ...`，因为 ambient system interpreter 可能与 `pyproject.toml`/`uv.lock` 依赖不一致。
- provider-specific parsing 和 compatibility assumptions 必须留在 `openviking/codeint/providers/codegraph.py`；MCP 只消费 normalized service models。
- 新 code tools 内部不要调用 `service.fs.read`、`grep` 或 `glob` 来补充 evidence。fallback orchestration to search/read 属于 client 或后续 Vikingbot routing，不属于本 MCP tool story。
- 除非必要，不要复制 HTTP request Pydantic models。优先使用小型 MCP-facing validation helpers 加 `CodeOperationRequest`。
- 如果 FastMCP structured content 接入会引发大范围 endpoint 变化，保持 deterministic text output，把 structured output 留作 future enhancement。

### Previous Story Intelligence

- Story 4.1 已完成并通过 review。它通过已有 `/api/v1/code-intelligence/*` 增加 stable Rust `ov code status|symbols|definition|callers|callees|impact`，实现 safe DTO rendering、fallback handling，且不访问 Codegraph-native。
- Story 4.2 已完成并通过 review。它只在 Rust CLI 增加 trusted local `ov codegraph workspace|exec`，包含 readonly native command allowlist、local workspace validation、symlink escape hardening，且不暴露给 MCP/Bot/HTTP。
- Story 4.2 review follow-up 专门加固 local native path validation，并拒绝 attached short `-p` path override。本 story 不得通过 MCP 暴露 native exec 来削弱该边界。
- Epic 3 已完成 service/API/path-safety foundation。Story 4.3 应主要是 surface adapter 和 tests，不是 service rewrite。
- 当前 worktree 有大量未提交的 Epic 2、Epic 3、Story 4.1、Story 4.2 artifacts。以当前文件为事实源，不要 reset、checkout 或 revert unrelated changes。

### Architecture And Contract Requirements

- Bot、CLI、HTTP 和 MCP 都消费 `CodeIntelligenceService`；raw native Codegraph execution 只属于 trusted-local CLI。
- Query path 只能使用 ready index，绝不 build、rebuild、wait、refresh、reindex、mark stale 或修改 lifecycle metadata。
- Stable operation set 严格为 `status`、`symbols`、`definition`、`callers`、`callees`、`impact`。
- Codegraph-backed `references` 和 `outline` 从 V1 deferred。既有 AST code surfaces 仍是 compatibility surfaces，不是 Code Intelligence V1。
- External outputs 只允许 user-safe resource URI、relative path、line range、bounded snippet、normalized metadata、safe fallback 和 safe warnings。
- strict path redaction 必须在 service、HTTP、MCP、Bot 和 stable CLI 之间 fail-closed。

### Git Intelligence Summary

- 观察到的最近 5 条 commit titles：
  - `feat: harden bot readonly resource access`
  - `docs: add codegraph integration bmad plan`
  - `Fix dir ops locks (#3054)`
  - `fix(openclaw-plugin): support config headers (#3044)`
  - `feat(plugins): stdio MCP proxy, remote marketplace install, and type-quota recall for memory plugins (#3039)`
- 最近工作反复强调 readonly/resource boundaries、path redaction、local/native boundary separation 和 targeted regression tests。

### Latest Technical Information

- 官方 MCP Tools specification 说明了 `tools/list` discovery、`tools/call` invocation、可选 `inputSchema`/`outputSchema`、可选 `annotations`、structured content、tool execution errors，以及输入校验、访问控制、rate limiting 和输出清洗等安全要求。[Source: https://modelcontextprotocol.io/specification/2025-11-25/server/tools]
- 官方 MCP schema reference 说明 `ToolAnnotations` 字段包括 `readOnlyHint`、`destructiveHint`、`idempotentHint`、`openWorldHint`；同时明确 annotations 只是 hints，client 不应基于 untrusted server 的 annotations 做工具使用决策。[Source: https://modelcontextprotocol.io/specification/draft/schema]
- 官方 MCP Python SDK README 在 2026-07-09 显示 v1.x 是 production stable line，v2 仍是 pre-release；本 story 不应迁移到 SDK v2，也不应依赖 v2-only API。[Source: https://github.com/modelcontextprotocol/python-sdk]
- 仓库 dependency metadata 在 `pyproject.toml` 声明 `mcp>=1.27.0`，`uv.lock` pin 为 `mcp==1.27.0`；story 创建时 ambient `python3` interpreter 观察到 `mcp 1.26.0`，因此实现验证优先使用 `uv run` 或 project-managed environment。
- 本地 introspection 确认当前安装的 `FastMCP.tool(...)` signature 支持 `annotations` 和 `structured_output`，`mcp.types.ToolAnnotations` 包含 `readOnlyHint`、`destructiveHint`、`idempotentHint`、`openWorldHint`。在真正测试环境中依赖这些参数前需要再确认。

### Testing Requirements

实现后的最小 focused validation：

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code_intelligence.py
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code.py tests/server/test_mcp_endpoint.py
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py
git diff --check
```

如果实现除 MCP code 外只额外触碰 docs，也仍运行以上 focused tests 和 `git diff --check`；不要在没有必要时跑 broad Python suite。

继承自前序 stories 的 broader-suite caveats：

- 完整 `uv run pytest -q -p no:cacheprovider -o addopts=''` 之前在 collection 阶段被 unrelated `tests/oc2ov_test/conftest.py` unknown hook `pytest_html_report_title` 阻塞。
- 排除 `tests/oc2ov_test` 的 full suite 之前被 unrelated missing optional dependencies `psutil` 和 `google.genai` 阻塞。

### Project Structure Notes

- MCP endpoint code 保持在 `openviking/server/mcp_endpoint.py`。
- Code Intelligence service/path safety code 保持在 `openviking/codeint/`，除非 focused regression 证明已有 helper bug。
- HTTP API 保持在 `openviking/server/routers/code_intelligence.py`，本 story 不应修改。
- Rust CLI files 保持在 `crates/ov_cli/src/`，本 story 不应修改。
- Vikingbot code 保持在 `bot/`，本 story 不应修改。
- story 创建期间未发现 `project-context.md` persistent facts。
- 无 UX artifact；用户可见行为限于 MCP tool discovery、tool invocation、安全 text/structured output 和 handled fallback。

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 4.3]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/architecture.md#Bot Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Constraints]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Endpoint Namespace]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Request Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#URI Boundary]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Path Mapping]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Budgets]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Security Contract]
- [Source: _bmad-output/specs/spec-codegraph-integration/implementation-plan.md#Phase 3 CLI and MCP]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#4-native-exec-exposure]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Redaction test matrix]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: _bmad-output/implementation-artifacts/4-1-add-stable-ov-code-cli.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/4-2-add-trusted-ov-codegraph-native-cli.md#Dev Notes]
- [Source: docs/agent-memory/log/2026-07-09-stable-ov-code-cli.md]
- [Source: docs/agent-memory/log/2026-07-09-trusted-ov-codegraph-cli.md]
- [Source: docs/agent-memory/log/2026-07-09-trusted-ov-codegraph-review-fix.md]
- [Source: openviking/server/mcp_endpoint.py]
- [Source: tests/server/test_mcp_endpoint.py]
- [Source: tests/server/test_mcp_endpoint_code.py]
- [Source: openviking/server/routers/code_intelligence.py]
- [Source: openviking/codeint/service.py]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/__init__.py]
- [Source: https://modelcontextprotocol.io/specification/2025-11-25/server/tools]
- [Source: https://modelcontextprotocol.io/specification/draft/schema]
- [Source: https://github.com/modelcontextprotocol/python-sdk]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- 2026-07-09: Red phase confirmed `tests/server/test_mcp_endpoint_code_intelligence.py` failed during collection before implementation because the six MCP code intelligence tools were not registered/exported.
- 2026-07-09: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code_intelligence.py` → 38 passed.
- 2026-07-09: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code.py tests/server/test_mcp_endpoint.py` → 79 passed.
- 2026-07-09: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py` → 122 passed.
- 2026-07-09: `uv run ruff check openviking/server/mcp_endpoint.py tests/server/test_mcp_endpoint_code_intelligence.py` → passed.
- 2026-07-09: `python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check` → passed.
- 2026-07-09: `git diff --check` → passed.
- 2026-07-09: Review follow-up LOW resolved: `mcp_lifespan()` readiness log now derives the registered tool count and names from `mcp.list_tools()` instead of stale hard-coded `19 tools`.
- 2026-07-09: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code_intelligence.py` → 38 passed.
- 2026-07-09: `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code.py tests/server/test_mcp_endpoint.py` → 79 passed.
- 2026-07-09: `uv run ruff check openviking/server/mcp_endpoint.py tests/server/test_mcp_endpoint_code_intelligence.py tests/server/test_mcp_endpoint_code.py tests/server/test_mcp_endpoint.py` → passed.
- 2026-07-09: `git diff --check` → passed.

### Completion Notes List

- Created by `bmad-create-story` as a ready-for-dev story artifact.
- Story 创建阶段仅限 story artifact 和 sprint tracking；本次 dev 阶段已完成产品代码与测试实现。
- Ultimate context engine analysis completed - comprehensive developer guide created。
- Story context 已吸收 Story 4.1 stable `ov code` CLI 与 Story 4.2 trusted local `ov codegraph` CLI 的已完成现状。
- 新增 `code_status`、`code_symbols`、`code_definition`、`code_callers`、`code_callees`、`code_impact` 六个 FastMCP readonly tools，并为新增 tools 设置 `ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)`。
- 新 MCP code tools 使用 `validate_strict_resource_uri` 在调用 service 前拒绝非 `viking://resources/...` 输入，并镜像 HTTP 的 `query`/`symbol`、`limit`、`depth`、`include_snippets` 边界。
- operation tools 通过 `CodeOperationRequest` 调用 `get_service().code_intelligence` stable methods；`code_status` 使用 readiness/status 路径；同步 service 调用通过 `run_in_threadpool` 执行。
- MCP formatter 返回 deterministic compact text；保留 fallback mode/reason、warnings、counts 和 safe evidence rows，并二次过滤本地路径、workspace/index path、provider stdout/stderr、stack trace 与 Codegraph-native marker。
- 未修改 HTTP Code Intelligence router、service/path mapping、provider parsers、Rust CLI、Vikingbot 或 lifecycle/reindex/admin surface；现有 AST MCP tools 保持独立兼容。
- Resolved LOW review finding: readiness log observability now reports the actual registered 22 MCP tools, including `recall`, `list_watches`, and `cancel_watch`, by deriving names from `mcp.list_tools()`.

### File List

- `_bmad-output/implementation-artifacts/4-3-add-mcp-readonly-code-tools.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `openviking/server/mcp_endpoint.py`
- `tests/server/test_mcp_endpoint_code_intelligence.py`
- `docs/agent-memory/index.md`
- `docs/agent-memory/log/2026-07-09-mcp-readonly-code-tools.md`

### Change Log

- 2026-07-09: 创建 Story 4.3，范围限定为 MCP readonly code tools，复用 stable service/HTTP contract，加入 strict resource URI 与 redaction guardrails，吸收 Story 4.1/4.2 连续上下文，明确排除 Story 4.4/Epic 5 范围，并设置状态为 `ready-for-dev`。
- 2026-07-09: 实现 6 个 MCP readonly Code Intelligence tools，接入 stable `CodeIntelligenceService`/`CodeOperationRequest`、strict `viking://resources/...` 输入校验、handled fallback 输出、MCP discovery/annotations 和 redaction-focused tests；story 与 sprint 状态更新为 `review`。
- 2026-07-09: Addressed code review LOW follow-up: fixed MCP readiness log observability drift by deriving the 22-tool count/name list from registered FastMCP tools; story and sprint remain `review`.
- 2026-07-09: Senior Developer Review closeout completed with final `Approve`; story and sprint status moved to `done`.

## Senior Developer Review (AI) Closeout

### Final Verdict

Approve. Re-review verdict remains `Approve`, `Total Issues = 0`.

### Finding Closure

- LOW observability drift is closed: `mcp_lifespan()` now derives registered tool count and names dynamically from `mcp.list_tools()`.
- Registration/discovery coverage now asserts the exact 22 MCP tool names, including the six Story 4.3 readonly Code Intelligence tools.

### Validation Summary

- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code_intelligence.py` -> 38 passed.
- `uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_mcp_endpoint_code.py tests/server/test_mcp_endpoint.py` -> 79 passed.
- `uv run ruff check openviking/server/mcp_endpoint.py tests/server/test_mcp_endpoint_code_intelligence.py tests/server/test_mcp_endpoint_code.py tests/server/test_mcp_endpoint.py` -> passed.
- `git diff --check` -> passed.
- Direct `mcp.list_tools()` verification -> 22 tools.

### Scope Review

No scope crossing observed. Closeout did not modify product code or tests, and Story 4.4 / Epic 5 remain untouched.

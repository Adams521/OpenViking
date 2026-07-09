---
baseline_commit: 4af406d3811b797854febcfefc3b105906de6b9a
---

# Story 4.4: Add Vikingbot Code Tools And Router

Status: done

<!-- Note: Validation is optional. Run validate-create-story for quality check before dev-story. -->

## Story

作为 Vikingbot 用户，
我希望代码结构问题被路由到 Code Intelligence，设计/背景问题继续使用 OpenViking search/read，广泛实现理解问题能组合两类只读证据，
以便 Vikingbot 在 `qa_readonly` 模式下安全、快速、准确回答代码库问题。

## Acceptance Criteria

1. Vikingbot 新增且只新增 6 个 readonly code tools：`openviking_code_status`、`openviking_code_symbols`、`openviking_code_definition`、`openviking_code_callers`、`openviking_code_callees`、`openviking_code_impact`。
2. 新 tools 只接受严格 `viking://resources/...` scope；本地路径、HTTP URL、裸 `viking://`、`viking://user/...`、query/fragment URI、encoded slash 绕过、空值和非字符串值必须在调用 service/HTTP 前拒绝。
3. 新 tools 复用已完成的 Code Intelligence V1 stable service/HTTP/MCP 语义和边界：`symbols` 需要非空 `query`；`definition|callers|callees|impact` 需要非空 `symbol`；可选 `kind`、`limit`、`depth`、`include_snippets` 与 HTTP/MCP 同义且同界限。
4. 新 tools 不得调用 Codegraph CLI、trusted native `ov codegraph`、provider-native command、`.codegraph`、workspace/index/local path，也不得解析 provider-native JSON；所有 Bot 用户可见输出只来自 stable safe DTO 或等价 stable HTTP response。
5. `qa_readonly` allowlist 加入 6 个 `openviking_code_*` tools，并继续允许既有 `openviking_search`、`openviking_read`、`openviking_multi_read`、`openviking_list`、`openviking_grep`、`openviking_glob`；shell、write、raw local file、web/image、memory mutation、`openviking_add_resource` 和 native exec 仍必须在 schema 与 execution 两层被阻断。
6. `QueryRouter` 使用 hard rules 优先分类：
   - `code`：who calls、where defined、definition、callers、callees、impact、symbol/class/function/method、C++ qualified symbol、file + line navigation；
   - `search`：design/background/docs/config/general knowledge；
   - `grep_read`：exact text、literal string、file content；
   - `hybrid`：需要 semantic docs/resource evidence 与 code symbol evidence 共同回答的 broad implementation understanding。
7. ambiguous prompt 可以使用 structured LLM routing fallback，但只能产出受 schema 约束的 route JSON，例如 `route`、`confidence`、`resource_scope`、`code_query`、`search_query`；后端根据 allowlist 和 route 决定可用 tools，LLM 不得自由选择 raw provider tools、native commands 或任意本机能力。
8. 当 Codegraph/code index unavailable、missing、building、stale、failed、incompatible 或 provider query failed 时，Vikingbot 将该情况作为 handled readonly response：明确说明 code graph intelligence 当前不可用，并使用或建议 OV search/read/grep fallback evidence；不得泄露 provider stack trace、stderr/stdout、本机路径或 workspace/index path。
9. Bot code tool 输出必须被预算和二次过滤：允许 `viking://resources/...`、safe relative path、line range、bounded snippet、safe score/counts/fallback/warnings；不得包含 `/home/`、`/tmp/openviking-upload`、`/var/lib/openviking`、source checkout path、workspace/index/internal path、`.codegraph`、`metadata.json`、`build.lock`、raw stdout/stderr、`Traceback` 或 `viking://user/...`。
10. Story 4.4 不得改变或扩展 stable `ov code` CLI、trusted native `ov codegraph` CLI、MCP code tools、HTTP Code Intelligence endpoint、provider compatibility suite、telemetry/admin status、reindex/stale lifecycle、Codegraph-backed `references` 或 Codegraph-backed `outline`；只在 Bot code tools/router/allowlist 所需的最小边界内复用既有 stable contract。
11. 验证完成后，focused Bot code tools/router/allowlist/redaction tests、既有 Bot readonly regressions、必要的 Code Intelligence service/router regressions 和 `git diff --check` 必须通过。

## Tasks / Subtasks

- [x] 新增 Vikingbot readonly code tool surface（AC: 1, 2, 3, 4, 8, 9, 10）
  - [x] 新建 `bot/vikingbot/agent/tools/ov_code.py` 或等价窄模块，定义 6 个 `openviking_code_*` tools。
  - [x] 每个 tool 使用与 MCP/HTTP 同义的参数 schema、required field、limit/depth/include_snippets bounds 和 concise error text。
  - [x] 使用 `validate_strict_resource_uri` 或完全等价的严格 `viking://resources/...` 校验；不要复用只检查 `viking://` 前缀的宽松校验。
  - [x] 通过已有 `CodeIntelligenceService` stable boundary 或已有 OpenViking HTTP client stable endpoint 调用；选择必须保持 request-scoped `openviking_connection` / account context，与 `ToolContext` 和 `VikingClient` 当前模式兼容。
  - [x] 如果需要扩展 `bot/vikingbot/openviking_mount/ov_server.py`，只增加稳定 code-intelligence helper；不得影响 search/read/list/grep/glob/add_resource 现有行为。
  - [x] tool result 返回 deterministic compact text，包含 operation/status、resource URI、index status、fallback mode/reason、安全 warnings、counts 和 bounded evidence rows。
  - [x] 对 fallback 状态返回 handled output，不抛出 provider/native failure 给 Bot 用户。
- [x] 注册 tools 且保持 Bot tool registry 安全边界（AC: 1, 4, 5, 10）
  - [x] 在 `bot/vikingbot/agent/tools/factory.py` 注册 6 个 code tools；它们是 readonly OpenViking tools，不属于 shell/file/web/memory mutation。
  - [x] 保持 `ToolRegistry.get_definitions()` 和 `execute()` 的 allowed/disabled hard gate 不被绕过。
  - [x] 不在 Bot 中注册 `codegraph`、`workspace`、`exec`、`reindex`、`references`、`outline` 或 provider-native command tools。
- [x] 更新 `qa_readonly` allowlist（AC: 5）
  - [x] 在 `bot/vikingbot/channels/access_policy.py` 将 6 个 `openviking_code_*` tools 加入 `RESOURCE_QA_ALLOWED_TOOLS`。
  - [x] 保持 `RESOURCE_QA_DISABLED_TOOLS` 中 shell/write/raw-local-file/web/image/memory mutation/add_resource 禁用项有效。
  - [x] 确保 OpenAPI resource QA、channel policy merge、tool schema list 和 execution path 都只暴露 allowlist 内 tools。
- [x] 实现 QueryRouter 和 Bot 只读路由提示（AC: 6, 7, 8, 10）
  - [x] 新增 `bot/vikingbot/agent/query_router.py` 或等价窄模块，定义 `code|search|grep_read|hybrid` route class、hard-rule classifier 和 deterministic fallback。
  - [x] hard rules 必须先于 structured LLM fallback；structured fallback 只能返回 schema-constrained route JSON。
  - [x] route 结果只能生成 Bot 可执行的 allowlist tool plan 或 route guidance；如果按 turn 收窄 allowed tools，必须是 `RESOURCE_QA_ALLOWED_TOOLS` 的子集。
  - [x] 更新 `bot/vikingbot/agent/context.py` 的 `qa_readonly` system prompt，使其说明何时使用 code tools、search/read、grep/read 和 hybrid evidence，同时保留“无本机能力、无 shell/write/raw file、只读 resource scope”的身份边界。
  - [x] 在 `bot/vikingbot/agent/loop.py` 中接入 router 时，不得恢复 profile/memory commit、不得允许 slash command、不得绕过 `allowed_tools` execution guard。
- [x] 增加 focused tests 和 regressions（AC: 1-11）
  - [x] 新增 `bot/tests/test_ov_code_tools.py` 或等价测试，覆盖 tool registration、valid request mapping、strict invalid URI、required `query`/`symbol`、limit/depth bounds、fallback handled output、redaction 和 account/context propagation。
  - [x] 新增 `bot/tests/test_query_router.py` 或等价测试，覆盖 code/search/grep_read/hybrid hard rules，包括 who-calls、where-defined、design background、exact text、broad implementation prompts。
  - [x] 更新 `bot/tests/test_channel_access_policy.py`，断言 `qa_readonly` allowlist 包含 6 个 code tools，且 dangerous tools、`openviking_add_resource`、native exec/raw file tools 仍被禁用。
  - [x] 更新 `bot/tests/test_agent_loop_outcome.py`，断言 resource-only schema/execution gate 允许 code tools 但继续阻断非 allowlist tools，且 routing/prompt 不触发 memory/profile/session commit paths。
  - [x] 保留既有 `bot/tests/test_ov_file_readonly.py` 行为，证明 search/read/list/grep/glob 严格 resource-only 语义未回归。
  - [x] 若修改 Code Intelligence service/HTTP helper，运行相关 `tests/server/test_api_code_intelligence.py`、`tests/codeint/test_service.py`、`tests/codeint/test_path_mapping.py` regressions。
- [x] 执行验证并记录结果（AC: 11）
  - [x] `uv run pytest -q -p no:cacheprovider -o addopts='' bot/tests/test_channel_access_policy.py bot/tests/test_ov_file_readonly.py bot/tests/test_agent_loop_outcome.py bot/tests/test_ov_code_tools.py bot/tests/test_query_router.py`
  - [x] 如有 codeint service/HTTP helper 改动：`uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py`
  - [x] `uv run ruff check bot/vikingbot/agent bot/vikingbot/channels bot/tests`
  - [x] `python3 -m py_compile bot/vikingbot/agent/tools/ov_code.py bot/vikingbot/agent/query_router.py`
  - [x] `git diff --check`

## Dev Notes

### Scope Boundary

- Story 4.4 只负责 Vikingbot code tools/router 和 Bot `qa_readonly` allowlist/routing 能力。
- 范围内：
  - `openviking_code_status|symbols|definition|callers|callees|impact` 6 个 Bot readonly tools；
  - Bot `qa_readonly` allowlist 扩展；
  - `QueryRouter` 的 `code|search|grep_read|hybrid` route hard rules；
  - Bot resource-only prompt/route guidance；
  - fallback、redaction、budget 和 focused Bot tests。
- 范围外：
  - telemetry/admin status；
  - reindex/stale lifecycle；
  - provider compatibility regression suite；
  - stable `ov code` CLI、trusted native `ov codegraph` CLI、MCP code tools、HTTP API surface 的新增能力；
  - Codegraph-backed `references` 或 `outline`。

### Previous Story Intelligence

- Story 4.1 已完成 stable `ov code status|symbols|definition|callers|callees|impact` CLI；它通过 `/api/v1/code-intelligence/*` 消费 stable HTTP contract，不调用 Codegraph CLI，不解析 provider-native JSON，不暴露 workspace/index/local path。
- Story 4.2 已完成 trusted-local `ov codegraph workspace|exec`；该 native surface 只属于本机诊断，原生 workspace path、stdout/stderr 和 provider-native output 不得暴露给 Bot/HTTP/MCP/stable CLI。
- Story 4.3 已完成 MCP readonly code tools；MCP 侧已有 strict resource URI、`CodeOperationRequest`、fallback handled output、redaction 和 deterministic compact text 的实现与测试，可作为 Bot tool 语义参考，但不得把 MCP endpoint 当作 Bot runtime dependency。

### Current Implementation Context

- `bot/vikingbot/channels/access_policy.py` 当前 `RESOURCE_QA_ALLOWED_TOOLS` 只包含 `openviking_search`、`openviking_read`、`openviking_multi_read`、`openviking_list`、`openviking_grep`、`openviking_glob`；Story 4.4 需要加入 6 个 `openviking_code_*` tools。
- `bot/vikingbot/agent/tools/registry.py` 已在 schema discovery 与 execution 两层执行 `allowed_tools`/`disabled_tools` 过滤；实现不得绕过这个 hard gate。
- `bot/vikingbot/agent/tools/factory.py` 当前注册 OpenViking resource tools 来自 `ov_file.py`；新增 code tools 应按同一 registry 模式接入。
- `bot/vikingbot/agent/tools/ov_file.py` 已有 `_resource_only_context()` 和 `_is_strict_resource_uri()` 约束 search/read/list/grep/glob/resource operations；code tools 应使用 Code Intelligence 严格 URI helper，而不是宽松前缀判断。
- `bot/vikingbot/agent/context.py` 当前 resource-only prompt 只描述 OpenViking resource tools；Story 4.4 需要加入 code/search/grep/hybrid route guidance，同时保留无本机能力与只读边界。
- `bot/vikingbot/agent/loop.py` 在 `qa_readonly` 下已经跳过 profile/memory commit paths、拒绝 resource-only slash commands，并把 `RESOURCE_QA_ALLOWED_TOOLS` 传给 tool registry；router 接入不得改变这些安全属性。
- `bot/vikingbot/openviking_mount/ov_server.py` 的 `VikingClient` 已封装 search/read/list/grep/glob/add_resource 等 OpenViking client 行为；若 Bot code tools 走 HTTP stable endpoint，优先在这里添加窄 helper 以复用 request-scoped connection/context。
- `openviking/codeint/models.py`、`openviking/codeint/service.py`、`openviking/server/routers/code_intelligence.py` 和 `openviking/server/mcp_endpoint.py` 已定义 stable operation、request/response、fallback、budget 和 redaction 语义；Story 4.4 应消费这些语义，不重新定义 provider contract。

### Safety And Redaction Guardrails

- 所有 Bot-visible code intelligence evidence 必须保持 resource-domain 表达：`viking://resources/...` 和 safe relative path 可以出现，本机绝对路径、OV data dir、temp upload path、source checkout path、workspace/index path 和 provider internals 不可以出现。
- `qa_readonly` 不是普通聊天增强模式；它是只读资源问答模式。不要让 router 或 prompt 恢复 shell、本地文件、web/image、memory mutation、resource ingestion、native exec 或 broad tool choice。
- Codegraph unavailable 是正常 handled state，不是 Bot crash。用户可见文案应说明 code graph intelligence unavailable 并转向 OV search/read/grep fallback evidence。
- `openviking_multi_read` 既有行为可能返回完整内容；code tools 必须有独立 budget，不能假设 multi_read budget 能保护 code evidence。

### Testing Standards

- focused Bot tests 应优先使用 fake/stub `CodeIntelligenceService` 或 fake `VikingClient`，断言 request shape、安全 filtering 和 fallback handling，而不是依赖真实 Codegraph index。
- router tests 应覆盖 hard-rule determinism，不依赖外部 LLM。
- redaction tests 应直接断言 forbidden substrings 不出现在 tool text、route guidance 或任何 structured payload 中。
- 若本 story 没有修改 codeint service/HTTP/MCP/CLI，相关 regressions 可作为 optional confidence checks；不要因 Story 4.4 去扩展这些 surfaces。

### Project Structure Notes

- Bot code tools：`bot/vikingbot/agent/tools/ov_code.py` 或等价窄模块。
- Bot tool registry：`bot/vikingbot/agent/tools/factory.py`。
- Bot readonly policy：`bot/vikingbot/channels/access_policy.py`。
- Bot router：`bot/vikingbot/agent/query_router.py` 或等价窄模块。
- Bot prompt/loop integration：`bot/vikingbot/agent/context.py` 与必要的 `bot/vikingbot/agent/loop.py` 最小改动。
- OpenViking client helper（仅如需要）：`bot/vikingbot/openviking_mount/ov_server.py`。
- Tests：`bot/tests/` 下新增/更新 focused Bot tests。
- story 创建期间未发现 `project-context.md` persistent facts。
- 无 UX artifact；用户可见行为限于 Vikingbot readonly tool availability、routing choice、fallback copy 和 safe answer evidence。

### References

- [Source: _bmad-output/planning-artifacts/epics.md#Story 4.4]
- [Source: _bmad-output/planning-artifacts/prd.md#Functional Requirements]
- [Source: _bmad-output/planning-artifacts/prd.md#Non-Functional Requirements]
- [Source: _bmad-output/planning-artifacts/architecture.md#Bot Contract]
- [Source: _bmad-output/planning-artifacts/architecture.md#Security Contract]
- [Source: _bmad-output/planning-artifacts/implementation-readiness-codegraph-integration.md#Resolved Blockers]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Capabilities]
- [Source: _bmad-output/specs/spec-codegraph-integration/SPEC.md#Constraints]
- [Source: _bmad-output/specs/spec-codegraph-integration/bot-routing.md#Tool set]
- [Source: _bmad-output/specs/spec-codegraph-integration/bot-routing.md#Routing classes]
- [Source: _bmad-output/specs/spec-codegraph-integration/bot-routing.md#Router contract]
- [Source: _bmad-output/specs/spec-codegraph-integration/bot-routing.md#Fallback behavior]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Endpoint Namespace]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Request Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/api-contract.md#Response Fields]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#URI Boundary]
- [Source: _bmad-output/specs/spec-codegraph-integration/path-security-budget.md#Budgets]
- [Source: _bmad-output/specs/spec-codegraph-integration/operational-contract.md#Security Contract]
- [Source: _bmad-output/specs/spec-codegraph-integration/implementation-plan.md#Phase 4 Bot Integration]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#4-native-exec-exposure]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Redaction test matrix]
- [Source: docs/design/2026-07-08-codegraph-v1-contract-freeze.md#Fallback and logging contract]
- [Source: docs/design/2026-07-08-codegraph-spike-results.md#Vikingbot qa_readonly current allowlist]
- [Source: _bmad-output/implementation-artifacts/4-1-add-stable-ov-code-cli.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/4-2-add-trusted-ov-codegraph-native-cli.md#Dev Notes]
- [Source: _bmad-output/implementation-artifacts/4-3-add-mcp-readonly-code-tools.md#Dev Notes]
- [Source: bot/vikingbot/channels/access_policy.py]
- [Source: bot/vikingbot/agent/tools/base.py]
- [Source: bot/vikingbot/agent/tools/registry.py]
- [Source: bot/vikingbot/agent/tools/factory.py]
- [Source: bot/vikingbot/agent/tools/ov_file.py]
- [Source: bot/vikingbot/agent/context.py]
- [Source: bot/vikingbot/agent/loop.py]
- [Source: bot/vikingbot/openviking_mount/ov_server.py]
- [Source: bot/tests/test_channel_access_policy.py]
- [Source: bot/tests/test_ov_file_readonly.py]
- [Source: bot/tests/test_agent_loop_outcome.py]
- [Source: openviking/codeint/models.py]
- [Source: openviking/codeint/service.py]
- [Source: openviking/server/routers/code_intelligence.py]
- [Source: openviking/server/mcp_endpoint.py]

## Dev Agent Record

### Agent Model Used

GPT-5 Codex

### Debug Log References

- 2026-07-09: 由 `bmad-create-story` 创建；story 创建阶段未修改产品代码。
- 2026-07-09: `bmad-dev-story` implementation 从 baseline `4af406d3811b797854febcfefc3b105906de6b9a` 开始；sprint status 设置为 `in-progress`。
- 2026-07-09: 已添加 Vikingbot readonly Code Intelligence tools、QueryRouter、`qa_readonly` allowlist/prompt/loop 集成和 focused tests。
- 2026-07-09: 已完成必要验证：focused Bot pytest、Code Intelligence regressions、ruff、py_compile 和 `git diff --check`。
- 2026-07-09: Review follow-up red phase confirmed MEDIUM redaction finding with poisoned response `resource_uri` and uppercase `STDERR`/`STDOUT`/`TRACEBACK` regression tests.
- 2026-07-09: Fixed Bot code tool secondary output filter to print validated request URI and perform case-insensitive unsafe marker/local path filtering.
- 2026-07-09: Review follow-up validation completed: focused Bot pytest, Code Intelligence regressions, ruff, py_compile, and `git diff --check`.

### Review Follow-up

- [x] 2026-07-09 [MEDIUM] Fixed Bot-visible redaction bypass for response `resource_uri` and uppercase unsafe markers by treating response DTO fields as untrusted, outputting the prevalidated request URI, and filtering unsafe markers case-insensitively.

### Completion Notes List

- 由 `bmad-create-story` 创建为 ready-for-dev story artifact。
- Story 创建阶段仅限 story artifact 和 sprint tracking；未修改产品代码。
- Story context 已吸收 Story 4.1 stable `ov code` CLI、Story 4.2 trusted local `ov codegraph` CLI、Story 4.3 MCP readonly code tools 的已完成现状。
- 范围明确限定为 Vikingbot code tools/router 和 Bot `qa_readonly` allowlist/routing；Epic 5、CLI、MCP、HTTP、新 provider capability、`references`/`outline` 均保持范围外。
- 实现且只实现 6 个 Vikingbot readonly code tools，包含 strict `viking://resources/...` URI 校验、stable HTTP helper 调用、stable DTO/等价 response 格式化、handled fallback output 和二次 redaction。
- 将 `QueryRouter` hard rules 与 schema-constrained fallback guidance 集成进 `qa_readonly`，同时保持 allowlist/disabled execution gates，不恢复 profile、memory、slash-command、shell、write、web/image 或 native exec 访问。
- 增加 code tools/router/allowlist/agent-loop readonly gates focused tests，并完成 exact validation command 所需的 lint 清理。
- ✅ Resolved review finding [MEDIUM]: Bot-visible redaction can no longer be bypassed by poisoned response `resource_uri` or uppercase `STDERR`/`STDOUT`/`TRACEBACK` variants; regression tests cover poisoned top-level `resource_uri`, local paths, and uppercase unsafe markers.
- Clean BMAD Senior Developer Review (AI) closeout recorded with final Verdict `Approve`; initial MEDIUM finding is confirmed fixed, validation evidence remains passing, no scope crossing was identified, and no product or test code was changed during closeout.

### File List

- `_bmad-output/implementation-artifacts/4-4-add-vikingbot-code-tools-and-router.md`
- `_bmad-output/implementation-artifacts/sprint-status.yaml`
- `bot/vikingbot/agent/tools/ov_code.py`
- `bot/vikingbot/agent/tools/factory.py`
- `bot/vikingbot/channels/access_policy.py`
- `bot/vikingbot/agent/query_router.py`
- `bot/vikingbot/agent/context.py`
- `bot/vikingbot/agent/loop.py`
- `bot/vikingbot/openviking_mount/ov_server.py`
- `bot/tests/test_ov_code_tools.py`
- `bot/tests/test_query_router.py`
- `bot/tests/test_channel_access_policy.py`
- `bot/tests/test_agent_loop_outcome.py`
- `bot/tests/test_feedback_stats.py`
- `bot/tests/test_openviking_api_key_type.py`
- `bot/vikingbot/agent/__init__.py`
- `bot/vikingbot/agent/skills.py`
- `bot/vikingbot/agent/subagent.py`
- `bot/vikingbot/agent/tools/__init__.py`
- `bot/vikingbot/agent/tools/spawn.py`
- `bot/vikingbot/agent/tools/websearch/__init__.py`
- `bot/vikingbot/agent/tools/websearch/ddgs.py`
- `bot/vikingbot/agent/tools/websearch/registry.py`
- `bot/vikingbot/channels/discord.py`
- `bot/vikingbot/channels/slack.py`
- `bot/vikingbot/channels/telegram.py`
- `bot/vikingbot/channels/utils.py`
- `bot/vikingbot/channels/whatsapp.py`
- `docs/agent-memory/log/2026-07-09-vikingbot-code-tools-router.md`
- `docs/agent-memory/log/2026-07-09-vikingbot-code-tools-redaction-review-fix.md`
- `docs/agent-memory/index.md`

### Change Log

- 2026-07-09: 创建 Story 4.4，范围限定为 Vikingbot readonly code tools、QueryRouter、Bot `qa_readonly` allowlist 和安全 fallback/redaction；复用已完成 Code Intelligence stable service/HTTP/MCP 语义，并设置状态为 `ready-for-dev`。
- 2026-07-09: 实现 Story 4.4 Vikingbot readonly code tools、QueryRouter、`qa_readonly` allowlist/prompt/loop 集成、focused tests 和必要 lint 清理；状态更新为 `review`。
- 2026-07-09: 修复 code review Changes Requested MEDIUM redaction finding：Bot code tools 输出已验证 request URI，response DTO top-level `resource_uri` 不再可信，unsafe marker/local path 过滤改为大小写不敏感；状态保持 `review`。
- 2026-07-09: Closed out BMAD Senior Developer Review (AI) re-review approval for Story 4.4 with final Verdict `Approve`, confirmed the MEDIUM finding fixed, no scope crossing, and moved Story 4.4 plus Epic 4 tracking to `done`.

## Senior Developer Review (AI) Closeout

### Review Date

2026-07-09

### Final Verdict

Approve. Re-review verdict is `Approve` with `0 blocking issues`.

### Finding Closure

- Initial review requested changes for one MEDIUM Bot-visible redaction finding.
- MEDIUM is closed: Bot formatter no longer trusts response top-level `resource_uri`, unsafe marker/path checks are case-insensitive, and poisoned-output regression tests passed.

### Validation Summary

- Bot focused suite -> 82 passed, 4 warnings.
- Code Intelligence regressions -> 122 passed, 4 warnings.
- `uv run ruff check bot/vikingbot/agent bot/vikingbot/channels bot/tests` -> passed.
- `python3 -m py_compile bot/vikingbot/agent/tools/ov_code.py bot/vikingbot/agent/query_router.py` -> passed.
- `git diff --check` -> passed.

### Scope Review

No scope crossing observed. Closeout only updated Story 4.4 and sprint tracking; no product code or test code was changed, and Epic 5 story states remain untouched.

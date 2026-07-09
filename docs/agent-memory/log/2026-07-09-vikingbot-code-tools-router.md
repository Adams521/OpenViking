---
title: Vikingbot readonly Code Intelligence tools and router
summary: 记录 Story 4.4 为 Vikingbot qa_readonly 增加 6 个 openviking_code_* 工具、QueryRouter 路由指导、allowlist 扩展和安全 fallback/redaction。
created: 2026-07-09
author: Codex
tags: [vikingbot, code-intelligence, readonly, router, safety]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: bot/vikingbot
memory_status: draft
---

# Vikingbot readonly Code Intelligence tools and router

Story 4.4 在 Vikingbot `qa_readonly` 模式新增 6 个只读代码智能工具：

- `openviking_code_status`
- `openviking_code_symbols`
- `openviking_code_definition`
- `openviking_code_callers`
- `openviking_code_callees`
- `openviking_code_impact`

实现边界：

- Bot code tools 只接受 `validate_strict_resource_uri` 认可的 `viking://resources/...`，在创建 OpenViking client 或调用 HTTP helper 前拒绝本地路径、HTTP URL、裸 `viking://`、`viking://user/...`、query/fragment、encoded slash、空值和非字符串值。
- Bot tools 走 `VikingClient` request-scoped OpenViking connection，再调用 stable `/api/v1/code-intelligence/*` HTTP contract；不调用 Codegraph CLI、trusted native `ov codegraph`、provider-native command、`.codegraph` 或本机 workspace/index path。
- 用户可见输出只格式化 stable safe DTO 或等价 stable HTTP response，并二次过滤本机绝对路径、OV data-dir、temp upload、source checkout/workspace/index path、provider stdout/stderr、stack trace、`.codegraph`、`metadata.json` 和 `viking://user/...`。
- provider/index unavailable、missing、building、stale、failed、incompatible 或 query failed 都作为 handled readonly fallback 文本返回，提示使用 OpenViking search/read/grep evidence。
- `qa_readonly` allowlist 增加 6 个 `openviking_code_*` tools，shell/write/raw local file/web/image/memory mutation/add_resource/native exec 仍由 schema 和 execution gate 阻断。
- 新增 `QueryRouter` hard rules：`code`、`search`、`grep_read`、`hybrid`；hard rules 先于 structured fallback，route guidance 和 route tool set 均限制在 `RESOURCE_QA_ALLOWED_TOOLS` 子集。
- `ContextBuilder` 和 `AgentLoop` 在 `qa_readonly` 下追加代码/搜索/grep/hybrid 使用指导，且不恢复 history/profile/memory commit/slash command 能力。

验证入口：

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' bot/tests/test_channel_access_policy.py bot/tests/test_ov_file_readonly.py bot/tests/test_agent_loop_outcome.py bot/tests/test_ov_code_tools.py bot/tests/test_query_router.py
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py
uv run ruff check bot/vikingbot/agent bot/vikingbot/channels bot/tests
python3 -m py_compile bot/vikingbot/agent/tools/ov_code.py bot/vikingbot/agent/query_router.py
git diff --check
```

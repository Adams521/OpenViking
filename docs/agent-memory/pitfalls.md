---
title: Pitfalls
summary: 已知坑点、安全边界、误判和排障提示。
created: 2026-07-07
author: jiaxi.dai
tags: [pitfalls, safety, debugging]
---

# Pitfalls

## 安全和敏感信息

- 不要把真实密钥、token、内部账号、个人绝对路径、私钥、证书或一次性数据清单写入文档、测试、提交信息或日志。
- 如果项目需要凭证，只记录凭证来源、占位符格式和获取流程，不记录真实值。

## 验证边界

- `python3 -m pytest` 默认读取 `pyproject.toml` 的 `--cov=openviking --cov-report=term-missing`；当前环境如果没有 `pytest-cov`，即使只跑 `--version` 也会因无法识别 `--cov` 退出。需要只验证 pytest 本体时可加 `-o addopts=''`，真正跑测试应安装 test/dev 依赖。
- 模型、embedding、rerank、HTTP 服务端、远程向量库、对象存储和 OAuth provider 相关测试可能需要网络、凭证或本地 `ov.conf`，不要把这些配置写入仓库记忆。
- `make build` 不是轻量验证；它会触发前端构建、原生扩展构建、editable 安装和可选 `maturin` 构建。
- `web-studio` 的 `npm run build/test/lint` 需要先满足 Node 依赖，通常要在 `web-studio/` 下执行。
- 本轮对当前本地代码做过最小验证：`python3 -m py_compile` 覆盖 10 个已修改 Python 文件；`python3 -m ruff check` 初次发现 `bot/vikingbot/agent/loop.py` 和 `bot/vikingbot/channels/openapi.py` import 排序问题，已用 `ruff check --fix` 修复。

## 常见误判

- OpenAPI 只读知识库问答不是普通 agent 访问：`access_mode=qa_readonly` 下应拒绝本地文件、shell、代码修改、后台任务、图片生成、web fetch/search、资源写入和 memory commit，并且只允许搜索/读取 `viking://resources/`。
- `disabled_tools` 有两层来源：OpenAPI request metadata 和 channel config；`BaseChannel` 合并后交给 `AgentLoop`，真正禁止发生在工具执行前。
- 只读模式会清空 history、profile user list、memory peer ids 和 memory owner user ids；不要在只读外部访问里依赖用户记忆或技能召回。
- 身份问题命中 `_is_identity_question` 时会绕开历史、experience recall 和 OpenViking tools；不要用记忆或检索内容扩写身份回答。
- `openviking_read` 是单 URI 工具；多 URI 或批量读取仍用 `openviking_multi_read`。
- `qwen3-coder-*` 不应按 OpenAI reasoning family 处理；DashScope/Qwen thinking 控制走 provider-specific `extra_body.enable_thinking`，不要发送顶层 `reasoning_effort`。
- `EmbeddingMsgConverter.content` 当前保持完整全文；下游向量库写入如需限长应在 adapter/collection 层处理，不要在入队消息层截断。
- `openviking-server doctor` 校验本地配置、模型访问和鉴权状态；`curl /health` 只说明服务进程已启动。
- 裸 HTTP 导入本地文件/目录不等价于 Python HTTP client/CLI：CLI 和 Python client 可自动上传本地路径，裸 HTTP 需要先走 `temp_upload`，目录还要先打包成 `.zip`。
- `openviking-server` 的轻量入口在 `openviking_cli/server_bootstrap.py`，实际服务创建在 `openviking/server/app.py` 和 `openviking/server/bootstrap.py`。
- `openviking/bin/`、`openviking/lib/`、`openviking/web_studio/dist/` 可能包含构建或打包制品；修改前先确认是否为源码还是生成产物。
- `.gitignore` 当前忽略 `AGENTS.md`；该文件已作为本地 Agent Memory 指针生成，但若要通过 Git 共享，需要显式调整 ignore 策略或 force-add。
- BMAD 安装后 `.claude/` 被仓库 `.gitignore` 忽略，但 `.agents/skills/`、`_bmad/`、`_bmad-output/` 和 `design-artifacts/` 当前不是全局忽略项；提交前要明确哪些是要共享的项目配置，哪些只是本地生成产物。
- `_bmad/config.toml` 标注 installer-managed，重跑安装器会再生成；持久团队覆盖应写 `_bmad/custom/config.toml`。`_bmad/custom/config.user.toml` 被 `_bmad/custom/.gitignore` 忽略。
- 当前工作树可能有用户未提交改动；开始编辑前看 `git status --short`，不要回退不属于本任务的修改。

## 排障线索

- 配置缺失或模型不可用时，先运行 `openviking-server init` 或 `openviking-server doctor`，再启动 `openviking-server`。
- CLI/HTTP client 连接问题先检查 `~/.openviking/ovcli.conf` 或 `OPENVIKING_CLI_CONFIG_FILE`；服务端配置问题检查 `~/.openviking/ov.conf` 或 `OPENVIKING_CONFIG_FILE`。
- 服务存活性可用 `curl http://localhost:1933/health` 验证；这不能替代 provider 鉴权和模型连通性验证。
- 文档记忆结构可用 `install_agent_memory.py --repo . --check` 验证；占位符清理可用 `--strict`。
- BMAD 安装状态可先看 `_bmad/_config/manifest.yaml`、`_bmad/config.toml`，再用 `find .agents/skills -mindepth 1 -maxdepth 1 -type d | wc -l` 和 `find .claude/skills -mindepth 1 -maxdepth 1 -type d | wc -l` 确认工具侧 skill 数量。

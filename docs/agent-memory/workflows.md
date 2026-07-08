---
title: Workflows
summary: 常用开发、测试、构建、发布、提交前和记忆维护流程。
created: 2026-07-07
author: jiaxi.dai
tags: [workflows, validation, release]
---

# Workflows

## 提交前 Agent 检查

1. 阅读 `AGENT_MEMORY.md` 和与任务相关的 `docs/agent-memory/` 文件。
2. 检查本次改动范围：`git status --short`。
3. 运行与改动相关的最小验证。
4. 如有行为、配置、流程、文档结构或发布变化，新增一条 `docs/agent-memory/log/YYYY-MM-DD-简短主题.md`。
5. 如本次沉淀出长期规则，同步更新 `product.md`、`architecture.md`、`decisions.md`、`pitfalls.md` 或 `workflows.md`。

## 本地开发验证

```bash
git status --short
python3 -m ruff check PATHS
python3 -m pytest TESTS_OR_FILE
cargo test -p CRATE_NAME
cd web-studio && npm run test
cd web-studio && npm run lint
cd web-studio && npm run build
```

验证选择规则：

- 文档或记忆改动：运行 `install_agent_memory.py --repo . --check` 和 `git diff --check`。
- Python 代码改动：优先运行相关 `pytest`，再按范围运行 `ruff check`。
- Rust CLI/RAGFS 改动：运行相关 crate 的 `cargo test -p CRATE_NAME` 或更小目标。
- Web Studio 改动：在 `web-studio/` 下运行 `npm run test`、`npm run lint` 或 `npm run build` 中最相关的命令。
- 服务端配置或 provider 改动：能本地启动时先运行 `openviking-server doctor`，服务启动后再用 `/health` 做存活性 smoke。
- Vikingbot channel/tool 权限改动：至少运行 `python3 -m ruff check` 和 `python3 -m py_compile` 覆盖相关 `bot/vikingbot/...` 文件；手工核对 `disabled_tools` 从 channel/request metadata 到 `AgentLoop` 执行拦截的链路，以及 `OVFileTool` 在 `qa_readonly` 下是否只允许 `viking://resources/`。
- VLM provider 参数改动：检查 `openviking/models/vlm/backends/` 和 `openviking_cli/utils/config/` 是否同步透传；对 reasoning models 特别核对 `max_tokens`/`max_completion_tokens`、temperature 和 `reasoning_effort`。
- BMAD 配置改动：优先重跑 `npx bmad-method install` 或使用 BMAD 自带 customize 机制；不要手改 installer-managed 的 `_bmad/config.toml` 后期待重装保留。

## 常见任务流程

### 新功能或增量开发

1. 确认需求、范围和验收方式。
2. 查阅相关架构、决策、坑点和既有工作流。
3. 做最小可验证切片。
4. 运行目标验证。
5. 更新日志和长期记忆。

### 修复问题

1. 复现或定位失败证据。
2. 查阅 `pitfalls.md` 和相关日志。
3. 最小化变更。
4. 增加或运行回归验证。
5. 记录根因、修复和验证。

## 发布或交付流程

- Python 包：`pyproject.toml` 使用 `setuptools`/`setuptools-scm`，`Makefile` 的 `build` 目标会构建原生扩展、安装 editable 包并处理 RAGFS Python binding。
- Rust CLI：`make build-cli` 会在 `crates/ov_cli` 构建开发版 CLI，并复制到 `openviking/bin/ov`。
- Web Studio：`make build-studio` 会在 `web-studio/` 执行 npm 构建，并复制 `dist` 到 `openviking/web_studio/dist/`；`OV_SKIP_STUDIO_BUILD=1` 可跳过。
- Docker：根目录有 `Dockerfile`、`docker-compose.yml`、`docker/` 和 `deploy/`，具体部署前以当前文件为准。

## Agent Memory 维护流程

1. 新增或更新 durable memory 后运行：

   ```bash
   python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check
   git diff --check
   ```

2. 如果检查模板残留，追加 `--strict`；严格检查失败时，逐个替换模板内容或删除不适用段落。
3. 日志保持 append-only：不要静默改旧日志的历史事实；新发现用新日志 supersede，再同步提升到核心文件。

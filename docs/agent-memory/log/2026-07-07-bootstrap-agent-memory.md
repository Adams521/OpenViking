---
title: 初始化 Agent Memory Plus
summary: 初始化索引化项目 Agent 记忆结构，包含入口、索引、核心文件和一事一文件日志目录。
created: 2026-07-07
author: jiaxi.dai
tags: [log, agent-memory, bootstrap]
---

# 2026-07-07 - 初始化 Agent Memory Plus

- 类型：文档
- 需求：建立一个由 Agent 维护、提交前更新、可索引、可渐进读取的中文项目记忆系统。
- 改动：新增 `AGENTS.md` 指针、`AGENT_MEMORY.md` 入口、`docs/agent-memory/index.md`、核心记忆文件和 `docs/agent-memory/log/`。
- 证据：读取了 `README.md`、`README_CN.md`、`pyproject.toml`、`Cargo.toml`、`Makefile`、`web-studio/package.json`、`bot/package.json`、`npm/cli/package.json`、`docs/zh/concepts/01-architecture.md`、`docs/zh/api/01-overview.md` 等当前仓库文件。
- 结论：OpenViking 当前是 Python/FastAPI + Rust RAGFS/CLI + Vite/React Studio 的上下文数据库仓库，默认通过 `ov`/`openviking`、`openviking-server`、Python SDK、HTTP API 和 Studio 暴露能力。
- 验证：运行 agent memory installer 的 `--check`、`git diff --check`；另验证 `make help`、`python3 --version`、`python3 -m pytest -o addopts='' --version`、`python3 -m ruff --version`、`cargo --version`、`npm --version`。
- 注意：直接运行 `python3 -m pytest --version` 会读取当前 `pyproject.toml` 的 coverage addopts；当前环境缺少 `pytest-cov` 时会报 `unrecognized arguments: --cov=...`。

---
title: 初始化中文 BMAD
summary: 使用 bmad-method install 在 OpenViking 初始化中文 BMAD，安装 bmm、tea、bmb、cis、wds 模块并配置 Codex/Claude Code skills。
created: 2026-07-07
author: jiaxi.dai
tags: [log, bmad, setup, codex, claude-code]
---

# 2026-07-07 - 初始化中文 BMAD

- 类型：工具链/项目配置
- 命令：按用户指定，通过本地代理执行 `npx bmad-method install --yes --directory . --modules bmm,tea,bmb,cis,wds --tools codex,claude-code --user-name Adams --communication-language 中文 --document-output-language 中文 --output-folder _bmad-output --set core.project_name=Nobody --all-stable`。
- 安装结果：
  - BMAD Core Module `v6.10.0`
  - BMad Method `v6.10.0`
  - Test Architect `v1.19.0`
  - BMad Builder `v2.1.0`
  - CIS `v0.2.1`
  - WDS `v0.4.3`
  - Codex skills：`.agents/skills/`，共 86 个 skill 目录
  - Claude Code skills：`.claude/skills/`，共 86 个 skill 目录
- 关键文件和目录：
  - `_bmad/config.toml`：共享 BMAD 配置，`document_output_language = "中文"`、`output_folder = "_bmad-output"`、`project_name = "Nobody"`。
  - `_bmad/config.user.toml`：个人安装回答，包含 `user_name = "Adams"` 和 `communication_language = "中文"`。
  - `_bmad/_config/manifest.yaml`：模块版本、来源、stable channel 和安装工具目标。
  - `_bmad-output/`：`planning-artifacts`、`implementation-artifacts`、`test-artifacts`。
  - `design-artifacts/`：WDS 目录 `A-Product-Brief`、`B-Trigger-Map`、`C-UX-Scenarios`、`D-Design-System`、`E-Development`。
- 验证：
  - 安装命令退出码为 0，输出 `BMAD is ready to use!`。
  - 用 Python `tomllib` 解析 `_bmad/config.toml` 和 `_bmad/config.user.toml` 成功，确认模块为 `bmb,bmm,cis,tea,wds`。
  - `find .agents/skills -mindepth 1 -maxdepth 1 -type d | wc -l` 返回 `86`。
  - `find .claude/skills -mindepth 1 -maxdepth 1 -type d | wc -l` 返回 `86`。
- 注意：
  - 当前仓库 `.gitignore` 忽略 `.claude/`，但不忽略 `.agents/skills/`、`_bmad/`、`_bmad-output/` 和 `design-artifacts/`。
  - `_bmad/config.toml` 是 installer-managed；持久覆盖应优先放到 `_bmad/custom/config.toml`。

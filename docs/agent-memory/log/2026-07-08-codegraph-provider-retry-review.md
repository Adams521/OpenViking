---
title: Codegraph Provider Retry Review
created: 2026-07-08
author: codex
tags: [code-intelligence, codegraph, provider, review]
---

# Codegraph Provider Retry Review

## 摘要

Story 2.2 retry review 收紧了 Codegraph provider probe 的两个 false-ready 边界。

## 事实

- `codegraph <unknown-command> --help` 在 Codegraph 1.2.0 会 exit 0 并输出顶层 help，不能作为命令能力存在的证据。
- 命令能力 help 必须是命令专属 `Usage: codegraph <command>`，并且 JSON-required 命令必须声明 `-j` 或 `--json`。
- Provider ready/promotable 前只接受 `workspace/.codegraph` 绝对路径证据，不再接受 `workspace.parent/.codegraph` sibling 位置。

## 验证

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py
uv run ruff check openviking/codeint tests/codeint/test_provider_codegraph.py
git diff --check
```

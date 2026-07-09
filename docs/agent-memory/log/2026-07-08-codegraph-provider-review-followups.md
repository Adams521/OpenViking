---
title: Codegraph Provider Review Follow-ups
created: 2026-07-08
author: codex
tags: [code-intelligence, codegraph, provider, review]
---

# Codegraph Provider Review Follow-ups

## 摘要

Story 2.2 review follow-ups 修正了 Codegraph 1.2.0 provider probe 的三个高风险误判：真实 status schema 解析、缺失 capability 证据、缺失或相对路径证据。

## 事实

- Codegraph `1.2.0` 的 `status -j` 输出使用 `index.builtWithExtractionVersion` 和 `index.currentExtractionVersion`；本地验证值为 `24`。
- `status -j` 真实输出不包含 `capabilities` 字段；provider adapter 不能把缺失字段当作全能力 ready。
- `projectPath` 和 `indexPath` 必须作为显式绝对路径证据存在，且必须落在 OV-managed workspace 和预期 `.codegraph` 位置内。

## 验证

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py
uv run ruff check openviking/codeint tests/codeint/test_provider_codegraph.py
git diff --check
```

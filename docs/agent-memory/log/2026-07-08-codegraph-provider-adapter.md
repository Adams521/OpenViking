---
title: Codegraph Provider Adapter
created: 2026-07-08
author: codex
tags: [code-intelligence, codegraph, provider, testing]
---

# Codegraph Provider Adapter

## 摘要

Story 2.2 增加了 `openviking/codeint/providers/`，只实现 provider probe/build adapter，不接入 `add_resource` 生命周期、HTTP、Bot、MCP 或稳定 CLI。

## 变更

- `CodeIntelligenceProvider` 目前只暴露 `probe(...)` 和 `build(...)`。
- `CodegraphProvider` 内部负责 Codegraph CLI 调用、版本/schema/capability 兼容检查、JSON 解析、OV-managed workspace 校验和错误归一化。
- Build adapter 只允许 `<ov-data-dir>/code_indexes/<account>/<resource>/builds/<build_id>/workspace` 形状的 staging workspace，并只调用 `codegraph init <workspace>` 或 `codegraph index <workspace>`。
- Probe 允许检查 `active/workspace` 或 staging workspace，但 provider 返回的 workspace/index path 必须落在 OV-managed workspace 边界内。
- Provider-native 解析逻辑保留在 `openviking/codeint/providers/codegraph.py`，上层只消费 `ProviderProbe`/`ProviderBuildResult` 和 sanitized `CodeIndexLastError`。

## 验证

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py
uv run ruff check openviking/codeint tests/codeint/test_provider_codegraph.py
git diff --check
```

结果：`21 passed`，`ruff` 通过，`git diff --check` 通过。

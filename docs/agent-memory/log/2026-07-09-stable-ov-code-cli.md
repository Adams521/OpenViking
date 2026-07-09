---
title: Stable ov code CLI
created: 2026-07-09
author: codex
tags: [code-intelligence, cli, rust, testing]
---

# Stable ov code CLI

## 摘要

Story 4.1 为 Rust `ov` CLI 增加稳定 `ov code` command group：`status`、`symbols`、`definition`、`callers`、`callees`、`impact`。该 CLI 只消费现有 `/api/v1/code-intelligence/*` HTTP 合同，不调用 Codegraph CLI、不读取 `.codegraph`、不解析 provider-native JSON，也不触发 build/wait/reindex 或索引生命周期变更。

## 变更

- `crates/ov_cli/src/main.rs` 定义 `CodeCommands` 并接入 parser、dispatch、pre-parse config gate、plain-help group 和 `--sudo` 不支持边界。
- `crates/ov_cli/src/client.rs` 增加窄 `code_*` HTTP helper，使用现有 `get`/`post` 和 `compact_request_body`，operation body 只发送 `resource_uri`、`query`/`symbol`、`kind`、`limit`、`depth`、`include_snippets`。
- `crates/ov_cli/src/commands/code.rs` 负责 table 渲染；JSON 继续走 `output_success`，table 只渲染服务安全字段、fallback 和 warnings，不展示 internal/workspace/index path、provider stdout/stderr、`.codegraph` 或本地临时路径。
- `crates/ov_cli/src/help_ui.rs` 将 `code` 加入顶层帮助和命令组帮助，子命令具体参数仍由 Clap 自动帮助展示。

## 验证

```bash
cargo test -p ov_cli code
cargo test -p ov_cli cli_parses_code
cargo test -p ov_cli pre_parse_config_gate
cargo test -p ov_cli
uv run pytest -q -p no:cacheprovider -o addopts='' tests/server/test_api_code_intelligence.py tests/codeint/test_service.py tests/codeint/test_path_mapping.py
```

结果：Rust 指定过滤测试与完整 `ov_cli` crate 测试通过；Python Code Intelligence API/service/path 回归 `122 passed`，仅有既有 Pydantic deprecation warnings。

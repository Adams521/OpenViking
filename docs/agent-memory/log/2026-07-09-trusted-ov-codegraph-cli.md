---
title: Trusted ov codegraph CLI
created: 2026-07-09
author: codex
tags: [code-intelligence, cli, rust, codegraph, testing]
---

# Trusted ov codegraph CLI

## 摘要

Story 4.2 为 Rust `ov` CLI 增加可信本机 `ov codegraph workspace|exec` command group。该入口只在本机读取 `ov.conf` 和 OV-managed code index metadata，要求 metadata ready，并允许本地可信调用者执行只读 Codegraph native commands。

## 变更

- `ov codegraph` 只定义 `workspace` 和 `exec` 两个 subcommands，并从 server-backed `ov code` HTTP surface 分离。
- `workspace <resource_uri>` 按 `OPENVIKING_CONFIG_FILE`、`~/.openviking/ov.conf`、`/etc/openviking/ov.conf` 顺序读取本地 config，扫描 `<storage.workspace>/code_indexes/**/metadata.json`，匹配 `resource_uri` 和 account，并校验 `status == "ready"`、`source_fingerprint`、`active/workspace`、`.codegraph` 和 `index_path`。
- `exec <resource_uri> -- <native args>` 只允许 `status`、`query`、`files`、`callers`、`callees`、`impact`、`node`、`explore`，拒绝 `-p`、`--path`、`--path=...`，再注入 OV-managed workspace 调用本地 `codegraph` binary。
- Native stdout/stderr/exit status 原样保留给可信本机 CLI caller；没有新增 HTTP client、server router、Python codeint、MCP、Vikingbot、telemetry、reindex、references 或 outline scope。

## 验证

```bash
cargo test -p ov_cli codegraph
cargo test -p ov_cli cli_parses_codegraph
cargo test -p ov_cli pre_parse_config_gate
cargo test -p ov_cli code
cargo fmt --check --package ov_cli
cargo check -p ov_cli --message-format=short
cargo test -p ov_cli
git diff --check
```

结果：指定 Rust CLI 过滤测试、完整 `ov_cli` crate 测试、格式检查、编译检查和 whitespace 检查均通过。

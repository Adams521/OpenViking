---
title: Trusted ov codegraph review fix
created: 2026-07-09
author: codex
tags: [code-intelligence, cli, rust, codegraph, security, testing]
---

# Trusted ov codegraph review fix

## 摘要

Story 4.2 review follow-up hardened trusted local `ov codegraph` path validation and native path-flag rejection.

## 变更

- `validate_ready_metadata` now requires canonical `workspace_path` to remain under the canonical Codegraph `resource_root` and `code_index_root`.
- Canonical `.codegraph` evidence must remain strictly under the canonical managed `workspace_path`; `.codegraph` symlinks escaping the workspace fail closed.
- Attached short path override forms such as `-p/tmp`, `-p=...`, and `-pfoo` are rejected before the native `codegraph` runner is invoked.
- Added regression tests for `active/workspace` symlink escape, `.codegraph` symlink escape, attached short `-p` rejection, and no-runner behavior.

## 验证

```bash
cargo test -p ov_cli codegraph
cargo test -p ov_cli cli_parses_codegraph
cargo test -p ov_cli pre_parse_config_gate
cargo test -p ov_cli code
cargo fmt --check --package ov_cli
cargo check -p ov_cli --message-format=short
cargo test -p ov_cli
cargo test -p ov_cli config_agent::tests::edit_clear_api_key_with_root_identity_becomes_root_as_normal
git diff --check
```

结果：Story 4.2 focused checks、格式检查和编译检查通过；完整 `ov_cli` crate gate 命中非 Story 4.2 范围 flaky `config_agent::tests::edit_clear_api_key_with_root_identity_becomes_root_as_normal`，该单测随后单独重跑通过。

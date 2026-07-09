---
title: Codegraph smoke default add-resource chat
summary: 记录 ov add-resource 省略 code_intelligence 时继承 server config、Codegraph 0-based column 兼容，以及 ov chat code tools smoke 验证。
created: 2026-07-09
author: codex
tags: [code-intelligence, codegraph, add-resource, vikingbot, cli]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: .
memory_status: draft
---

# Codegraph smoke default add-resource chat

## 摘要

本地 smoke 发现两个阻塞点：HTTP `add_resource` 省略 `code_intelligence` 时没有继承 server `code_intelligence` 默认配置；Codegraph 1.2.0 query JSON 会输出 0-based `startColumn`，provider 原先按 `>=1` 拒绝，导致 `ov code symbols/definition` fallback。

## 变更

- `ResourceService` 在未显式传入 `code_intelligence` 时从 server config 解析默认值；HTTP `AddResourceRequest.code_intelligence` 改为 `Optional[...] = None`，避免 request model 默认 disabled 覆盖 server config。
- Codegraph provider 将 column `0` 归一为 `1`，仍拒绝负数列和小于 1 的行号。
- Python `OVCLIConfig` 接受 Rust CLI 写入的 display/upload flags：`output`、`show_progress`、`verbose`，避免 Vikingbot code/search tools 因 ovcli.conf 兼容性失败。
- 增加回归测试覆盖 server config 默认继承、HTTP 省略字段转发为 `None`、Codegraph 0-based columns。

## Smoke 验证

使用临时 workspace 和 `./target/debug/ov`：

```bash
ov add-resource https://github.com/pypa/sampleproject --to viking://resources/experiments/sampleproject -o json
ov code status viking://resources/experiments/sampleproject -o json
ov code symbols viking://resources/experiments/sampleproject --query main -o json
ov code definition viking://resources/experiments/sampleproject --symbol main -o json
ov chat --message "请只使用 OpenViking code intelligence 工具查询 ..."
```

结果：`add-resource` 返回 `code_intelligence.provider=codegraph,status=building`；任务完成后 `ov code status` 为 `ready`，capabilities 包含 `symbols/definition/callers/callees/impact/status`；`ov code symbols/definition` 返回 `status=ok,provider=codegraph`，定位到 `src/sample/__init__.py:1-3`；`ov chat` 日志显示调用 `openviking_code_status` 和 `openviking_code_definition`，回答使用 `provider=codegraph,index_status=ready` 的结果。

## 注意

Rust `ov codegraph workspace|exec` 读取本地 `OPENVIKING_CONFIG_FILE`，不是 `OPENVIKING_CLI_CONFIG_FILE`。Vikingbot tool path 会通过 Python `openviking_cli` 读取 `ovcli.conf`，因此 Rust CLI 新增的配置字段需要同步到 Python schema。

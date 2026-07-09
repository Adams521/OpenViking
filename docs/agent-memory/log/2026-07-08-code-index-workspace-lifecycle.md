---
title: Code Index Workspace Lifecycle Foundation
created: 2026-07-08
updated: 2026-07-08
author: codex
tags: [code-intelligence, codegraph, lifecycle, workspace]
---

# Code Index Workspace Lifecycle Foundation

## 摘要

Story 2.3 增加了 OV-managed code index workspace、source snapshot materialization、metadata atomic persistence、per-resource locking 和 staging promotion primitives。该实现仍不接入 `add_resource`、HTTP、CLI、MCP、Bot 或稳定 query lifecycle。

## 事实

- `CodeIndexService` 以 `OpenVikingConfig.storage.workspace / "code_indexes"` 为默认根目录，也可在测试中注入 `code_index_root`。
- 每个 resource 使用 account/resource 的 slug-plus-hash 目录，不直接把 raw URI path segment 用作文件系统路径。
- Staging workspace 形状为 `<root>/<account>/<resource>/builds/<build_id>/workspace`；active workspace 形状为 `<root>/<account>/<resource>/active/workspace`，保持 Story 2.2 的 `workspace/.codegraph` provider guard。
- `ResourceSnapshotBuilder` 只通过 `VikingFS.ls(..., show_all_hidden=True, node_limit=LS_ALL_NODES)` 和 `VikingFS.read_file_bytes(...)` 读取已导入 resource 树，并过滤 OV/generated/provider/internal 文件和常见 build/cache/output 目录。
- `metadata.json` 使用 temp-file + fsync best effort + `os.replace` 写入；malformed/partial/identity-mismatched 或缺少 ready evidence 的 metadata 读取为 safe missing。
- Mutating staging/metadata/promotion operations require ownership of the per-resource `build.lock`; promotion writes ready metadata only after active workspace and `workspace/.codegraph` are in place.

## Review Follow-ups

- Snapshot materialization must not trust `entry["uri"]` from `VikingFS.ls()` when copying bytes. It derives the canonical child URI from the current parent URI plus safe child name, and rejects outside-resource or redirect-like listing entries.
- `ready` metadata is valid only when `workspace_path` resolves exactly to managed `active/workspace`, `index_path` resolves to or under `active/workspace/.codegraph`, and active/index evidence exists on disk.
- Promotion writes `building` metadata before moving active workspace, retains the old active backup until ready metadata is atomically replaced, and rolls back active plus terminal failed metadata if ready metadata persistence fails.
- Failed or incompatible non-promotable provider results now persist terminal metadata while preserving any existing active workspace; this prevents lifecycle status from staying stuck in `building`.

## 验证

```bash
uv run pytest -q -p no:cacheprovider -o addopts='' tests/codeint/test_models.py tests/codeint/test_provider_codegraph.py tests/codeint/test_index_service.py tests/codeint/test_snapshot_builder.py
uv run ruff check openviking/codeint tests/codeint
git diff --check
```

结果：`44 passed`，`ruff` 通过，`git diff --check` 通过。

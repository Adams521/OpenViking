---
title: Vikingbot code tools redaction review fix
summary: 记录 Story 4.4 review follow-up：Bot code tools 不再信任 response DTO top-level resource_uri，且 unsafe marker 检查改为大小写不敏感。
created: 2026-07-09
author: Codex
tags: [vikingbot, code-intelligence, readonly, redaction, review-fix]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: bot/vikingbot/agent/tools/ov_code.py
memory_status: draft
---

# Vikingbot code tools redaction review fix

Story 4.4 code review 发现 Bot-visible redaction 可被 poisoned stable response 绕过：

- formatter 直接输出 response DTO top-level `resource_uri`，如果 provider/stable response 被污染为 `viking://user/...` 或本机路径，会进入 Bot 输出。
- unsafe marker 检查大小写敏感，`STDERR`、`STDOUT`、`TRACEBACK` 等 uppercase variants 可穿透 warnings/errors。

修复边界：

- `openviking_code_*` formatter 输出已通过前置 `validate_strict_resource_uri` 校验的 request URI，不再信任 response DTO top-level `resource_uri`。
- 本机路径 regex 使用大小写不敏感匹配。
- unsafe marker 检查统一 lowercase 比较，覆盖 uppercase/lowercase/mixed-case variants。
- focused regression tests 覆盖 poisoned `viking://user/...`、本机路径 response URI、uppercase `STDERR`/`STDOUT`/`TRACEBACK` warnings/errors。

验证入口仍是 Story 4.4 的 focused Bot tests、Code Intelligence regressions、ruff、py_compile 和 `git diff --check`。

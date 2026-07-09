---
title: Vikingbot heartbeat disabled for local Feishu bot
summary: 记录本地 ov.conf 已关闭 bot heartbeat，避免 HEARTBEAT_OK 或 heartbeat 触发的内部消息被发到飞书用户侧。
created: 2026-07-08
author: Codex
tags: [vikingbot, heartbeat, feishu, config]
canonical_ref: main
last_verified_commit: 4af406d3811b797854febcfefc3b105906de6b9a
memory_scope: bot
memory_status: stable
---

# Vikingbot heartbeat disabled for local Feishu bot

## 变更

- 本地 `~/.openviking/ov.conf` 的 `bot.heartbeat.enabled` 已设置为 `false`。
- 目标是避免周期性 heartbeat 在会话中触发 agent，并把 `HEARTBEAT_OK` 或 heartbeat 相关总结通过飞书 channel 发给用户。

## 背景

Vikingbot 的 heartbeat 默认开启；配置 schema 中 `HeartbeatConfig.enabled` 默认值为 `true`。如果 `bot.heartbeat` 未显式配置，`vikingbot gateway` 会启动 heartbeat service。

## 验证

- 使用 `python3 -m json.tool ~/.openviking/ov.conf` 验证 JSON 配置合法。
- 使用 `.venv/bin/python -c 'from vikingbot.config.loader import load_config; print(load_config().heartbeat.enabled)'` 验证加载后的 heartbeat 为 `False`。

## 注意

- 该配置只影响本机默认 `OPENVIKING_CONFIG_FILE` 未覆盖时读取的 `~/.openviking/ov.conf`。
- 需要重启正在运行的 `vikingbot gateway` 进程后生效。

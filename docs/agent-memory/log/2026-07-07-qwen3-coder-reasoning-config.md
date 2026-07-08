---
title: qwen3-coder reasoning 配置
summary: 补记 qwen3-coder 按 OpenAI-compatible reasoning model 处理，并在 VLMConfig 中增加 reasoning_effort 透传。
created: 2026-07-07
author: jiaxi.dai
tags: [log, vlm, openai-compatible, qwen3-coder, reasoning]
---

# 2026-07-07 - qwen3-coder reasoning 配置

- 类型：模型配置/兼容性
- 背景：本地已验证 qwen3-coder-30b 作为 OpenAI-compatible reasoning model 使用时需要 reasoning 参数路径；该变更发生在 Agent Memory 建立前。
- 改动文件：
  - `openviking/models/vlm/backends/openai_vlm.py`
  - `openviking_cli/utils/config/vlm_config.py`
- 关键行为：
  - `_REASONING_MODEL_PREFIXES` 增加 `qwen3-coder`。
  - `_is_reasoning_model` 注释从 OpenAI reasoning-model families 扩展为 OpenAI-compatible reasoning models。
  - `VLMConfig` 增加 `reasoning_effort` 字段，默认 `low`。
  - credential provider 路径和普通 provider 路径都会在 `to_dict` 类配置输出中透传 `reasoning_effort`。
- 配置约束：
  - 记忆中只记录字段和行为，不记录真实 API key、私有 endpoint 或本地用户配置文件内容。
  - 使用 qwen3-coder 这类 reasoning-compatible 模型时，排查重点是 `max_completion_tokens`、默认 temperature 和 `reasoning_effort`。
- 验证：
  - `python3 -m py_compile openviking/models/vlm/backends/openai_vlm.py openviking_cli/utils/config/vlm_config.py`
  - `python3 -m ruff check openviking/models/vlm/backends/openai_vlm.py openviking_cli/utils/config/vlm_config.py`
- 风险：
  - 未在本轮重新发起真实模型请求；真实 provider 行为仍需用当前 `ov.conf` 和 `openviking-server doctor` 或相关 smoke 命令验证。

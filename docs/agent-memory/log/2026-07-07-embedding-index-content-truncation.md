---
title: embedding 索引内容截断（已废弃）
summary: 该记录描述的 EmbeddingMsgConverter content 截断方案已被后续 review 修正废弃；入队 content 应保持完整。
created: 2026-07-07
author: jiaxi.dai
tags: [log, embedding, queuefs, indexing, truncation]
---

# 2026-07-07 - embedding 索引内容截断（已废弃）

- 类型：稳定性/索引边界
- 背景：`EmbeddingMsgConverter` 会把全文写入 `context_data["content"]` 供 BM25 全文搜索；过大的文件内容会放大队列消息和索引写入风险。
- 改动文件：`openviking/storage/queuefs/embedding_msg_converter.py`
- 关键行为：
  - 新增 `CONTENT_MAX_BYTES = 60_000`。
  - 新增 `_truncate_utf8_bytes(text, max_bytes)`，超限时按 UTF-8 bytes 截断，并用 `errors="ignore"` 避免半截字符解码失败。
  - `context_data["content"]` 写入前，如果 `full_content` 是字符串，则应用该截断。
- 设计边界：
  - 该字段是索引/BM25 用内容，不是权威原文。
  - 需要完整内容时应通过 AGFS/VikingFS read 路径读取。
- 验证：
  - `python3 -m py_compile openviking/storage/queuefs/embedding_msg_converter.py`
  - `python3 -m ruff check openviking/storage/queuefs/embedding_msg_converter.py`
- 风险：
  - 当前未补单元测试覆盖多字节 UTF-8 边界、刚好等于上限、超限截断等 case；后续改该逻辑时建议补 focused tests。

> 后续修正：该方案破坏 `test_embedding_msg_converter_preserves_full_content_without_vikingdb_truncation` 既有契约，已恢复 `context_data["content"]` 完整保存。需要字段限长时应在下游 adapter/collection 层处理。

---
title: Agent Memory Index
summary: 项目 Agent 记忆索引、读取策略和条目 schema。
created: 2026-07-07
author: jiaxi.dai
tags: [agent-memory, index, schema]
canonical_ref: main
last_verified_commit: 22131233a9c2587f7de78b2b3cd05e048bc01da2
memory_scope: .
memory_status: draft
---

# Agent Memory Index

本目录保存 `OpenViking` 的项目级 Agent 记忆。Agent 应先读根目录 `AGENT_MEMORY.md`，再根据本索引读取相关条目。代码、配置、测试和当前文件系统是事实源；本目录用于减少重复探索，不替代验证。

## 核心文件

- [product.md](product.md) - 项目为什么存在、服务谁、核心范围和非目标。
- [architecture.md](architecture.md) - 当前实现、模块边界、技术栈、运行方式和验证入口。
- [decisions.md](decisions.md) - 长期有效的技术决策、取舍和替代方案。
- [pitfalls.md](pitfalls.md) - 已知坑点、安全边界、误判和排障提示。
- [workflows.md](workflows.md) - 常用开发、测试、构建、发布和提交前流程。

## 迭代日志

日志位于 [`log/`](log/)，使用一事一文件：

```text
docs/agent-memory/log/YYYY-MM-DD-简短主题.md
```

新增条目时，把最新条目链接追加到这里的“日志索引”顶部。

## 日志索引

- [2026-07-08 Codegraph V1 合同冻结](log/2026-07-08-codegraph-v1-contract-freeze.md) - 记录 Code Intelligence V1 的冻结合同、operation matrix、snapshot/source_fingerprint、外部 status allowlist、native exec 边界和 Epic 2 readiness。
- [2026-07-08 Codegraph 集成设计草案](log/2026-07-08-codegraph-integration-design.md) - 记录 OpenViking 使用 OV 管理的 resource-scoped Codegraph 索引增强代码智能的设计方向、边界和实施阶段。
- [2026-07-07 初始化中文 BMAD](log/2026-07-07-bmad-initialized.md) - 记录使用 `bmad-method install` 安装 BMAD 模块、中文配置、输出目录和工具目标。
- [2026-07-07 Vikingbot 只读知识库问答与身份策略](log/2026-07-07-vikingbot-readonly-knowledge-qa.md) - 记录 OpenAPI channel 的只读访问、禁用工具、身份问题隔离和单 URI read 工具。
- [2026-07-07 qwen3-coder reasoning 配置](log/2026-07-07-qwen3-coder-reasoning-config.md) - 记录 OpenAI-compatible reasoning model 处理、`reasoning_effort` 配置透传和本地验证范围。
- [2026-07-07 embedding 索引内容截断](log/2026-07-07-embedding-index-content-truncation.md) - 记录 embedding 入队 payload 的 `content` 字段 UTF-8 字节截断保护。
- [2026-07-07 初始化 Agent Memory Plus](log/2026-07-07-bootstrap-agent-memory.md) - 初始化索引化项目 Agent 记忆结构。

## Frontmatter Schema

每个核心文件和日志文件都使用相同 frontmatter：

```yaml
---
title: 简短标题
summary: 120 字以内摘要，帮助 Agent 判断是否需要阅读全文
created: YYYY-MM-DD
updated: YYYY-MM-DD # 可选，发生实质修改时添加或更新
author: 作者或 Agent
tags: [kebab-case, tags]
canonical_ref: 该 memory 验证所基于的主线分支或 ref
last_verified_commit: 该 memory 最后一次按代码核对的提交 hash
memory_scope: 该 memory 覆盖的仓库相对路径
memory_status: stable | draft | experimental | deprecated
---
```

约定：

- `title` 和 `summary` 面向未来 Agent，不写营销文案。
- `created` 是创建日期；不要为了“刷新”而改旧日志的创建日期。
- `updated` 只在条目实质变化时添加或更新。
- `tags` 使用英文 kebab-case，便于 grep。
- `canonical_ref`、`last_verified_commit`、`memory_scope`、`memory_status` 只要求在 `index.md` 中维护；其他核心文件可按需引用。
- 记忆内容应比 commit message 更完整，比设计文档更短。

## 维护原则

- 优先更新最具体的文件；不要把所有内容都堆进一个总文件。
- 日志记录事实、背景、验证和后续；稳定规则要提升到核心文件。
- 当记忆和代码冲突时，先指出冲突，再以验证后的代码为准更新记忆。
- 不记录真实密钥、token、内部账号、个人绝对路径或一次性敏感数据。

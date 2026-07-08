---
title: Product
summary: AI 智能体的上下文数据库
created: 2026-07-07
author: jiaxi.dai
tags: [product, scope, goals]
---

# Product

OpenViking 是面向 AI 智能体的开源上下文数据库，用统一的文件系统式组织方式管理 Agent 需要的 Resource、Memory 和 Skill。

## 为什么存在

- Agent 开发中上下文常分散在代码、向量库、文档和技能定义里，OpenViking 试图用统一目录树组织这些上下文。
- 项目用 L0/L1/L2 分层内容模型支持渐进式加载，降低一次性加载上下文的 token 压力。
- 项目支持目录递归检索、语义搜索和检索轨迹可观察性，便于调试传统 RAG 黑盒问题。
- 会话管理会压缩历史消息、工具调用和资源引用，并提取长期记忆。

## 面向谁

- 构建 AI Agent、需要长期记忆或知识库检索能力的开发者。
- 通过 Python SDK、HTTP API、CLI 或 MCP/Agent 集成接入上下文数据库的调用方。
- 需要部署 OpenViking Server、Web Studio、Vikingbot 或多租户服务的运维和平台开发者。

## 核心能力

- 统一上下文类型：Resource 用于相对静态知识，Memory 用于 Agent 学习记录，Skill 用于 Agent 可调用能力定义。
- 双层存储：AGFS/RAGFS 保存内容，向量索引保存 URI、向量和元数据引用。
- 多入口访问：嵌入式 Python API、Client-Server HTTP API、`ov`/`openviking` CLI、Web Studio 和 Go SDK。
- 解析与导入：支持 URL、文件、目录和多种文档格式导入，并异步生成语义摘要和索引。
- 会话与记忆：支持会话提交、压缩、归档和分类记忆提取。

## 非目标

- 不把 Agent Memory 文档当成事实源；代码、配置、测试和当前文档始终优先。
- 不在仓库文档中保存真实 API key、OAuth 状态、token、私钥、账号密码或个人本地绝对路径。
- 不默认替用户猜测模型 provider、模型名、API 地址、密钥或 workspace 路径；安装 SOP 要求缺配置时先确认。

## 稳定边界

产品目标应尽量独立于当前技术实现。技术栈、目录结构、部署方式和构建方式写在 [architecture.md](architecture.md)。

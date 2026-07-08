---
title: Architecture
summary: 当前实现架构、模块边界、技术栈和验证入口。
created: 2026-07-07
author: jiaxi.dai
tags: [architecture, stack, codebase]
---

# Architecture

本文件记录 `OpenViking` 当前如何实现。若项目重构或迁移，本文件应随实现更新；产品意图见 [product.md](product.md)。

## 仓库布局

```text
openviking/        Python 核心包：client、service、server、parse、retrieve、storage、session、telemetry 等
openviking_cli/    Python CLI/server bootstrap、配置加载和安装向导入口
crates/            Rust workspace：ov_cli、ragfs、ragfs-cache-redis、ragfs-python
src/               C/C++/CMake 相关原生扩展源码
web-studio/        Vite + React Web Studio 前端
bot/               Vikingbot 和多渠道 bot/gateway 集成
sdk/               跨语言 SDK，目前文档中包含 Go SDK
npm/cli/           npm 发布的 `@openviking/cli` 包装入口
docs/              中英文/日文产品、API、概念、部署和设计文档
tests/             Python 测试目录，`pyproject.toml` 的默认 pytest testpaths
deploy/ docker/    部署和容器相关文件
_bmad/             BMAD 安装配置、模块 manifest、帮助目录和共享脚本
.agents/skills/    BMAD 为 Codex 安装的本仓库本地 skills
.claude/skills/    BMAD 为 Claude Code 安装的 skills；当前仓库 .gitignore 忽略 .claude
_bmad-output/      BMAD planning/implementation/test artifacts 输出根目录
design-artifacts/  WDS 设计产物目录
```

## 模块边界

- `openviking/service/`：业务服务层，包含 FS、Search、Session、Resource、Relation、Pack、Debug 等服务，供 HTTP 和 CLI/SDK 复用。
- `openviking/server/`：FastAPI 服务端、路由、认证、配置、错误封装、Studio 静态资源挂载和运行期依赖注入。
- `openviking/parse/`：资源解析、内容抽取、TreeBuilder 和 L0/L1/L2 结构生成入口。
- `openviking/retrieve/`：意图分析、层级检索、配额召回和检索统计。
- `openviking/storage/`：VikingFS、向量索引、AGFS 内容写入、一致性和 schema 管理。
- `openviking/session/`：会话、压缩器、工具结果存储和记忆策略。
- `openviking/models/`：VLM、embedding、rerank 等模型后端；OpenAI reasoning families（GPT-5/o-series）走 `max_completion_tokens` 和 `reasoning_effort` 路径，DashScope/Qwen 兼容接口使用 provider-specific extra body。
- `openviking/storage/queuefs/`：语义处理/embedding 入队消息转换；当前 `EmbeddingMsgConverter` 保留用于 BM25 全文检索的完整 `content` 字段。
- `openviking_cli/`：`openviking-server` 的轻量入口、`init`/`doctor` 拦截和 Rust CLI 包装。
- `bot/vikingbot/`：Vikingbot agent loop、channel、tool registry 和 OpenViking tool 集成；OpenAPI channel 可通过 `disabled_tools`/`access_mode=qa_readonly` 做外部只读知识库问答。
- `crates/`：Rust CLI 与 RAGFS 原生能力；Python 包会携带 `openviking/lib/ragfs_python.abi3.so` 等制品。
- `web-studio/`：浏览器端 Studio，使用 Vite、React、TanStack、Tailwind 等前端栈。

## 技术栈

- 语言/运行时：Python 3.10+、Rust workspace、C/C++ 原生扩展、Node/Vite/React 前端，另有 Go SDK 文档。
- 构建系统：`setuptools`/`setuptools-scm`/`maturin`/CMake、Cargo、npm/Vite、Docker Compose。
- 测试系统：`pytest` 默认读取 `pyproject.toml`；前端使用 `vitest`、ESLint 和 Prettier；Rust 使用 Cargo 测试入口。
- 外部依赖：Embedding、VLM 和可选 rerank provider；可选向量后端包括 local/http/volcengine；AGFS 后端包括 localfs/s3fs/memory。
- 许可证：`pyproject.toml` 声明 `AGPL-3.0`；`npm/cli/package.json` 的 CLI 包装声明 `Apache-2.0`。

## 配置和安全边界

- 配置来源：服务端和嵌入式模式默认读取 `~/.openviking/ov.conf`，可用 `OPENVIKING_CONFIG_FILE` 或 `openviking-server --config` 指定；CLI/HTTP 客户端读取 `~/.openviking/ovcli.conf`，可用 `OPENVIKING_CLI_CONFIG_FILE` 指定。
- VLM 配置：`VLMConfig.reasoning_effort` 默认 `low`，用于 OpenAI-compatible reasoning models；provider 凭据路径和普通路径都需要透传该字段。
- Bot channel 配置：`BaseChannelConfig.disabled_tools` 可声明 channel 级禁用工具；`BaseChannel` 会合并 request metadata 并在存在禁用工具时设置只读访问模式。
- BMAD 配置：`_bmad/config.toml` 为安装器管理的共享配置，当前 `core.project_name = "Nobody"`、`document_output_language = "中文"`、`output_folder = "_bmad-output"`；`_bmad/config.user.toml` 存储个人安装回答。
- 敏感信息：不要写入真实密钥、token、账号密码、私钥或个人绝对路径。
- 外部系统：模型 provider、对象存储、VikingDB/远程向量服务、Docker、浏览器和网络都可能是运行或集成前置条件。
- 认证边界：默认 API key 模式下应使用绑定用户身份的 `user_key`/`admin_key` 访问数据面；`root_key` 仅用于管理操作。

## 默认验证入口

```bash
python3 ~/.codex/skills/project-agent-memory-workflow/scripts/install_agent_memory.py --repo . --check
git diff --check
make help
python3 -m pytest -o addopts='' --version
python3 -m ruff --version
cargo --version
npm --version
```

本轮只验证了文档记忆结构和工具入口可用性，没有运行完整项目测试。`python3 -m pytest --version` 会读取 `pyproject.toml` 的 coverage addopts；当前环境缺少 `pytest-cov` 时会报 `unrecognized arguments: --cov=...`，可用 `python3 -m pytest -o addopts='' --version` 验证 pytest 本体。

按改动范围选择更具体命令：

```bash
python3 -m pytest TESTS_OR_FILE
python3 -m ruff check PATHS
cargo test -p CRATE_NAME
cd web-studio && npm run test
cd web-studio && npm run lint
cd web-studio && npm run build
```

完整 `make build` 会检查 Python/Rust/CMake/C++ 依赖、构建 Studio、运行 `setup.py build_ext --inplace`、安装 editable 包，并尝试用 `maturin` 构建 RAGFS Python binding；运行前确认本地工具链和网络/依赖缓存。

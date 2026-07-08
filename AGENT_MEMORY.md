# Agent Memory

> 本文件是本仓库面向 Agent 的文档记忆入口。先读这里，再按任务需要展开到细节文件。代码和当前仓库文件始终是事实源；记忆可能滞后，使用前要按需验证。

## 读取顺序

1. 必读：[AGENTS.md](./AGENTS.md) - 当前仓库的执行约束和协作规则。
2. 必读：[AGENT_MEMORY.md](./AGENT_MEMORY.md) - 本文档记忆入口。
3. 按需：[docs/agent-memory/index.md](./docs/agent-memory/index.md) - 记忆索引、条目规范和 frontmatter schema。
4. 按需：[docs/agent-memory/product.md](./docs/agent-memory/product.md) - 产品/领域目标、用户、范围和非目标。
5. 按需：[docs/agent-memory/architecture.md](./docs/agent-memory/architecture.md) - 当前实现架构、模块边界、技术栈和验证入口。
6. 按需：[docs/agent-memory/decisions.md](./docs/agent-memory/decisions.md) - 已沉淀的技术决策和取舍。
7. 按需：[docs/agent-memory/pitfalls.md](./docs/agent-memory/pitfalls.md) - 已知坑点、安全边界和诊断线索。
8. 按需：[docs/agent-memory/workflows.md](./docs/agent-memory/workflows.md) - 常见开发、测试、构建、发布和排障流程。
9. 追溯：[docs/agent-memory/log/](./docs/agent-memory/log/) - 一事一文件的倒序迭代记录。

## 分层职责

- `AGENT_MEMORY.md`：短入口，只放读取策略、维护规则和当前项目速记。
- `index.md`：目录和 schema，帮助 Agent 先定位再展开。
- `product.md`：项目为什么存在、服务谁、解决什么问题；应尽量不随技术重写而失效。
- `architecture.md`：当前怎么实现；技术栈、目录、模块、运行方式和验证入口。
- `decisions.md`：长期有效的设计取舍，避免后续 Agent 重复争论。
- `pitfalls.md`：踩坑、风险、安全约束、容易误判的行为。
- `workflows.md`：可复用操作流程，例如测试、打包、提交前检查、发布。
- `log/`：每次功能、修复、重构、配置、发布或文档沉淀的一事一文件记录。

## 更新规则

- 改了行为、配置、文档结构、流程或修复重要问题：新增 `docs/agent-memory/log/YYYY-MM-DD-简短主题.md`。
- 发现稳定事实变化：更新 `product.md` 或 `architecture.md`，不要只写在日志里。
- 做出技术取舍：更新 `decisions.md`，记录背景、决定、影响和替代方案。
- 踩到坑或明确安全边界：更新 `pitfalls.md`，写清触发条件和规避方式。
- 改了流程、命令、发布方式：更新 `workflows.md`。
- 每条记忆都应能回答“后续 Agent 为什么需要知道这个”。

## 当前仓库速记

- 项目：OpenViking，面向 AI 智能体的开源上下文数据库，以文件系统范式统一管理 Resource、Memory 和 Skill。
- 运行时：Python 包与 FastAPI 服务端、Rust RAGFS/CLI workspace、Vite/React Web Studio、可选 Docker 部署。
- 入口：`ov`/`openviking` CLI、`openviking-server`、Python SDK `openviking.OpenViking`/`SyncHTTPClient`、`web-studio` 前端。
- 关键目录：`openviking/` 核心 Python 包，`openviking_cli/` CLI/server bootstrap，`crates/` Rust workspace，`web-studio/` 前端，`bot/` Vikingbot，`docs/` 中英文文档。
- 配置：默认读取 `~/.openviking/ov.conf`；HTTP 客户端和 CLI 可读取 `~/.openviking/ovcli.conf`。不要在记忆或测试中记录真实密钥。
- 当前本地改动已补记忆：Vikingbot OpenAPI 只读知识库问答访问、固定身份回答、`openviking_read` 单 URI 工具、qwen3-coder OpenAI-compatible 参数边界、embedding 索引内容保持完整。
- BMAD：已用 `bmad-method install` 初始化中文 BMAD，安装模块 `bmm`、`tea`、`bmb`、`cis`、`wds`，工具目标 `codex` 和 `claude-code`；主配置在 `_bmad/config.toml`，Codex skills 在 `.agents/skills/`。
- 默认验证：本轮只做文档记忆安装验证；代码改动应按范围运行 `python3 -m pytest`、`python3 -m ruff check ...`、`cargo test`、`npm run test/lint/build` 或更小目标命令。

📖 概述
Agent Framework 是一个开源的、模块化的智能代理框架，专为构建安全、可扩展的 AI Agent 系统而设计。它原生支持 本地敏感数据处理 + 云端大模型推理 的混合架构，并内置了 ReAct 决策循环、A2A 协议（Agent-to-Agent）和 MCP 协议（Model Context Protocol），让开发者能够快速搭建从单机到分布式集群的 Agent 应用。

核心特性
✅ 本地隐私保护 – 通过本地小模型自动脱敏，敏感信息永不离开用户环境

✅ ReAct Agent 引擎 – 基于 LangGraph 的状态机实现，支持思考-行动-观察循环

✅ 混合记忆系统 – 短期 Redis 缓存 + 长期向量数据库（Milvus/Qdrant）

✅ A2A 协议支持 – 轻量级 Agent 间通信，支持任务委派、能力发现

✅ MCP 工具集成 – 统一接入外部工具和数据源，告别碎片化集成

✅ 可插拔架构 – 内置技能（Skill）与插件（Plugin）系统，动态扩展能力

✅ 完整可观测性 – 集成 LangSmith，追踪每一次 Thought-Action-Observation

🚀 快速开始
前置要求
Docker & Docker Compose

Python 3.10+

本地模型运行环境（推荐 Ollama）

一键部署
bash
git clone https://github.com/your-org/agent-framework.git
cd agent-framework
docker-compose up -d
第一个 Agent
python
from agent_framework import Agent, tools

# 创建 Agent（自动使用本地安全处理器 + 云端模型）
agent = Agent(
    local_model="qwen3:7b",      # 本地脱敏模型
    cloud_model="gpt-4o",        # 云端推理模型
    memory="redis://localhost:6379",
    vector_store="milvus://localhost:19530"
)

# 运行任务
result = agent.run("帮我查询北京天气并发送邮件给 team@example.com")
print(result)
更多示例请查看 examples/。

🧱 架构设计
整体架构图
text
┌─────────────────────────────────────────────────────────────┐
│                      User Input                              │
└───────────────────────────┬─────────────────────────────────┘
                            ▼
┌─────────────────────────────────────────────────────────────┐
│            Local Safety Processor (本地模型)                 │
│  - 敏感信息识别与脱敏                                         │
│  - 敏感工具执行器（API Key/密码操作）                         │
└───────────────────────────┬─────────────────────────────────┘
                            │ A2A Protocol
                            ▼
┌─────────────────────────────────────────────────────────────┐
│              Cloud Reasoning Engine (云端模型)               │
│  - ReAct Loop (Thought → Action → Observation)              │
│  - 非敏感工具调用（通过 MCP）                                 │
│  - 子 Agent 委派（通过 A2A）                                 │
└─────────────────────────────────────────────────────────────┘
核心模块说明
模块	功能	技术实现
Local Safety Processor	本地敏感数据脱敏、敏感工具执行	Ollama + Qwen3-7B
Agent Core	ReAct 循环、状态管理	LangGraph + deepagents
Memory System	短期/长期记忆	Redis + Milvus
A2A Client	Agent 间通信、任务委派	JSON-RPC over HTTP/SSE
MCP Client	工具统一接入	MCP Python SDK
Observability	追踪、调试、评估	LangSmith
🛠 技术栈
组件	技术	说明
本地模型	Qwen3 / Llama 4 (Ollama)	轻量级，消费级 GPU 可运行
云端模型	GPT-4o / Claude / DeepSeek-V3	按需选择，支持 OpenAI API 兼容接口
Agent 框架	LangGraph + deepagents	状态机编排，原生支持子 Agent
短期记忆	Redis	会话级缓存，支持 TTL
长期记忆	Milvus / Qdrant	向量检索，支持混合搜索
A2A 协议	自研轻量实现	基于 JSON-RPC 2.0，支持 SSE 流式响应
MCP	MCP Python SDK	官方 SDK，生态持续扩展
容器化	Docker + Docker Compose	一键部署，隔离敏感组件
可观测性	LangSmith	专为 Agent 设计的追踪平台
📂 项目结构
text
agent-framework/
├── agent/                     # 核心 Agent 逻辑
│   ├── core.py                # ReAct 循环
│   ├── memory.py              # 短期/长期记忆管理
│   └── tools.py               # 工具抽象
├── local/                     # 本地安全处理器
│   ├── safety.py              # 脱敏逻辑
│   └── sensitive_executor.py  # 敏感工具执行器（开源版为空实现）
├── a2a/                       # A2A 协议实现
│   ├── client.py
│   └── server.py
├── mcp/                       # MCP 客户端适配器
├── skills/                    # 内置技能（天气、计算等）
├── plugins/                   # 插件示例
├── examples/                  # 使用示例
├── docker/                    # Docker 配置
├── tests/                     # 单元测试
├── pyproject.toml
├── LICENSE
└── README.md
🤝 贡献指南
我们欢迎所有形式的贡献！请阅读 CONTRIBUTING.md 了解如何提交 PR、报告问题或参与讨论。

开发环境搭建
bash
# 克隆仓库
git clone https://github.com/your-org/agent-framework.git
cd agent-framework

# 安装依赖
poetry install

# 运行测试
poetry run pytest
📄 许可证
本项目采用 Apache License 2.0 开源协议。您可以自由使用、修改、分发代码，但需保留版权声明。商业使用无需授权，但若您需要敏感工具执行器、企业级 SLA 等高级功能，请参阅商业版本。

📧 联系我们
项目主页: https://github.com/your-org/agent-framework

问题反馈: https://github.com/your-org/agent-framework/issues

商业咨询: business@your-company.com


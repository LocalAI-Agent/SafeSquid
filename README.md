# SafeSquid Agent Framework

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

A secure, modular agent framework for building AI agents with local privacy protection and cloud-based reasoning.

## 🚀 Quick Start

### Installation

```bash
# Clone the repository
git clone https://github.com/your-org/SafeSquid.git
cd SafeSquid

# Install with Poetry
poetry install

# Or with pip
pip install -e .
```

### One-Click Deployment

```bash
# Start all services (Redis, Milvus, Ollama)
docker-compose up -d
```

### First Agent

```python
import asyncio
from agent_framework import Agent
from agent_framework.skills.builtin import get_builtin_skills

async def main():
    # Create agent
    agent = Agent(
        local_model="qwen3:7b",
        cloud_model="gpt-4o",
        memory="redis://localhost:6379",
    )

    # Register built-in skills
    agent.register_tools(get_builtin_skills())

    # Run a task
    result = await agent.run("What is 25 + 17?")
    print(f"Result: {result}")

    await agent.close()

asyncio.run(main())
```

## ✨ Features

- **🔒 Local Privacy Protection** - PII detection and anonymization using local models
- **🧠 ReAct Agent Engine** - LangGraph-based state machine for reasoning + acting
- **💾 Hybrid Memory** - Redis (short-term) + Milvus/Qdrant (long-term vector)
- **🤝 A2A Protocol** - Lightweight Agent-to-Agent communication
- **🔌 MCP Integration** - Unified tool接入 via Model Context Protocol
- **📦 Plugin System** - Extensible skills and plugins
- **👁️ Observability** - LangSmith integration for tracing

## 📖 Documentation

- [Architecture Overview](#architecture)
- [API Reference](docs/api.md)
- [Examples](agent_framework/examples/)
- [Contributing Guide](CONTRIBUTING.md)

## 🏗 Architecture

```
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
```

## 🛠 Technology Stack

| Component | Technology | Description |
|-----------|------------|-------------|
| Local Model | Qwen3 / Llama 4 (Ollama) | Lightweight, runs on consumer GPU |
| Cloud Model | GPT-4o / Claude / DeepSeek-V3 | On-demand, OpenAI API compatible |
| Agent Framework | LangGraph + deepagents | State machine orchestration |
| Short-term Memory | Redis | Session caching with TTL |
| Long-term Memory | Milvus / Qdrant | Vector search |
| A2A Protocol | Custom lightweight | JSON-RPC 2.0 over HTTP/SSE |
| MCP | MCP Python SDK | Official SDK |
| Containerization | Docker + Compose | One-click deployment |
| Observability | LangSmith | Agent tracing |

## 📂 Project Structure

```
SafeSquid/
├── agent_framework/         # Core framework
│   ├── agent/               # Agent core (ReAct, tools, memory)
│   ├── local/               # Local safety processor
│   ├── a2a/                 # A2A protocol
│   ├── mcp/                 # MCP client
│   ├── skills/              # Built-in skills
│   ├── plugins/             # Plugin system
│   ├── examples/            # Usage examples
│   └── tests/               # Unit tests
├── docker/                  # Docker configuration
├── docker-compose.yml       # Main compose file
├── pyproject.toml           # Python project config
├── CONTRIBUTING.md          # Contribution guide
├── LICENSE                  # Apache 2.0
└── README.md                # This file
```

## 🧪 Running Tests

```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=agent_framework

# Run specific test module
poetry run pytest agent_framework/tests/test_safety.py
```

## 🤝 Contributing

We welcome contributions! Please see our [Contributing Guide](CONTRIBUTING.md) for details.

### Areas for Contribution

- Additional built-in skills
- Plugin examples
- MCP server integrations
- Documentation improvements
- Test coverage

## 📄 License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

## 📧 Contact

- **Project Home**: https://github.com/your-org/SafeSquid
- **Issues**: https://github.com/your-org/SafeSquid/issues
- **Email**: business@your-company.com

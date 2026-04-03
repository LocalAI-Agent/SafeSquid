# SafeSquid – Personal AI Assistant Framework

> **A Privacy-Enhanced Version of OpenClaw**
>
> Built on OpenClaw, focused on solving **user privacy data leakage** issues
>
> **Local Sensitive Information Sanitization · Local Tool Execution · Cloud Model Reasoning**

---

## Quick Overview

### What is this?

SafeSquid is an open-source AI personal assistant framework. Its core goal is to **solve privacy leakage issues in existing frameworks like OpenClaw**.

**Core Philosophy**:
- 📍 Sensitive information (emails, phones, addresses, etc.) is **identified and sanitized locally**
- 🔒 Built-in tools (files, calendars, etc.) execute in a **local sandbox**
- 🧠 Core reasoning is delegated to **cloud models** (OpenAI/vLLM/Ollama)
- 🔌 Connect to **cloud services** (email APIs, search APIs, etc.) via MCP protocol

### Differences from OpenClaw

| Feature | OpenClaw | SafeSquid (This Project) |
|---------|----------|-------------------------|
| Sensitive Information Handling | Sent directly to cloud model | Sanitized locally, placeholders sent |
| Tool Execution | All local | Built-in tools local + MCP services can connect to cloud |
| Memory System | Six-layer memory | Fully compatible with OpenClaw |
| Deployment | Python environment | Single binary + lightweight config |

---

## Architecture

```
User Input
   │
   ▼
┌─────────────────────────────────────────┐
│  Local Safety Processor                 │
│  - Sensitive information detection      │
│    (local NER model)                    │
│  - Replace with placeholders            │
│    [EMAIL:1], [PHONE:1], etc.           │
│  - Placeholder mappings stored          │
│    temporarily in memory                │
└─────────────────────────────────────────┘
   │
   │ Sanitized input
   ▼
┌─────────────────────────────────────────┐
│  Core Reasoning Engine (Cloud Model)    │
│  - ReAct loop (LangGraph)               │
│  - Memory system (OpenClaw compatible)  │
│  - Tool calling decisions               │
└─────────────────────────────────────────┘
   │
   │ Tool call request
   ▼
┌─────────────────────────────────────────┐
│  Tool Execution                         │
│  - Built-in tools: local sandbox        │
│  - MCP services: restore placeholders   │
│    → call cloud API                     │
│  - Secondary sanitization of results    │
└─────────────────────────────────────────┘
   │
   ▼
User Response
```

> 📖 **Deep Dive**: For detailed implementation of the sanitization flow, see [docs/SANITIZATION_FLOW.md](docs/SANITIZATION_FLOW.md)

---

## Core Features

### 1. Local Sensitive Information Sanitization

**Problem**: OpenClaw sends user input directly to cloud models, potentially leaking privacy.

**SafeSquid Solution**:
```
User Input: "Help me send an email to zhang@gmail.com"
         │
         ▼ Local NER model detection
         │
Output: "Help me send an email to [EMAIL:1]"
      (placeholder mapping stored in memory, 30-minute TTL)
```

**Supported Sensitive Types**:
| Type | Example | Sanitized |
|------|---------|-----------|
| Email | `user@example.com` | `[EMAIL:1]` |
| Phone | `13800138000` | `[PHONE:1]` |
| Address | `No. XX, Chaoyang District, Beijing` | `[ADDRESS:1]` |
| Person Name | `John Smith` | `[PERSON:1]` |
| ID Number | `110101199001011234` | `[ID:1]` |

**Sanitization Model Options**:
| Mode | Model | Memory | Latency | Best For |
|------|-------|--------|---------|----------|
| Lightweight | `dslim/bert-base-NER` | < 500MB | < 100ms | Low-end devices |
| Standard | `Qwen2.5-1.5B` | 1-2GB | < 300ms | Mainstream devices |
| High Accuracy | `Qwen2.5-7B` | 4-8GB | < 500ms | High-end devices |

**Model Selection Guide**:

| Use Case | Recommended Model | Reason |
|----------|-------------------|--------|
| English-only, simple entities | `ner` (BERT) | Fast, specialized for standard NER types |
| Chinese + English mixed | `qwen1.5b` | Better multilingual support, good balance |
| High privacy requirements | `qwen7b` | Best accuracy, catches edge cases |
| Low-end devices (<4GB RAM) | `ner` | Minimal memory footprint |
| Mainstream devices (8GB+ RAM) | `qwen1.5b` | Balanced accuracy/performance |
| High-end devices (16GB+ RAM) | `qwen7b` | Maximum accuracy |

**Model Comparison**:

| Aspect | NER (BERT) | Qwen2.5-1.5B | Qwen2.5-7B |
|--------|------------|--------------|------------|
| **Speed** | ⚡⚡⚡ Fastest (<100ms) | ⚡⚡ Moderate (~300ms) | ⚡ Slower (~500ms) |
| **Memory** | 💚 Light (<500MB) | 💙 Moderate (1-2GB) | 💜 Heavy (4-8GB) |
| **English NER** | ✅ Excellent | ✅ Good | ✅ Excellent |
| **Chinese NER** | ⚠️ Limited | ✅ Good | ✅ Excellent |
| **Context Understanding** | ⚠️ Basic | ✅ Good | ✅ Excellent |
| **Edge Cases** | ⚠️ May miss | ✅ Handles most | ✅ Handles all |

> **Implementation Note**: The current implementation uses NER as primary with regex fallback. LLM-based modes (`qwen1.5b`, `qwen7b`) require the `transformers` package with ML dependencies installed via `pip install -e ".[ml]"`.

### 2. Local Execution of Built-in Tools

**Problem**: Sensitive tools like file operations and calendar management should not leave the local device.

**SafeSquid Solution**:
- Built-in tools (file system, local calendar, local search) execute in a **sandbox**
- Restricted file system access scope
- Restricted network access (unless explicitly authorized by user)

### 3. Cloud Service Calls via MCP

**Problem**: Some services must connect to cloud APIs (e.g., sending emails, web search).

**SafeSquid Solution**:
- Connect to cloud services via **MCP protocol**
- Placeholders are restored locally before calling cloud APIs
- Results from cloud APIs undergo **secondary sanitization** before being sent to the reasoning engine

### 4. OpenClaw-Compatible Memory System

Fully compatible with OpenClaw's six-layer memory design:
- **Short-term Memory**: SQLite for conversation history
- **Long-term Memory**: Vector database (SQLite-vec / Chroma)
- **User Profile**: SQLite + JSON
- **Knowledge Base**: Files + vector index
- **Interaction History**: SQLite
- **Preference Learning**: SQLite statistics counters

---

## Project Structure

Modular design inspired by nanobot, combined with SafeSquid's privacy protection features:

```
SafeSquid/
├── agent/              # 🧠 Core reasoning engine
│   ├── loop.py         #    Agent loop (LLM ↔ tool execution)
│   ├── context.py      #    Prompt builder
│   ├── memory.py       #    Persistent memory (OpenClaw compatible)
│   ├── skills.py       #    Skill loader
│   ├── subagent.py     #    Background task execution
│   └── tools/          #    Built-in tools (with sandbox execution)
├── processor/          # 🔒 Local safety processor (SafeSquid core)
│   ├── sanitizer.py    #    Sensitive information detection & sanitization
│   ├── mapper.py       #    Placeholder mapping management
│   ├── executor.py     #    Built-in tool execution entry point
│   └── audit.py        #    Audit logging
├── skills/             # 🎯 Skill packages (built-in/community/user)
├── channels/           # 📱 Chat channel integrations (plugin support)
├── bus/                # 🚌 Message routing
├── cron/               # ⏰ Scheduled tasks
├── heartbeat/          # 💓 Active wake-up system
├── providers/          # 🤖 LLM providers (OpenAI/vLLM/Ollama)
├── session/            # 💬 Session management
├── mcp/                # 🔌 MCP integration (can connect to cloud)
│   ├── client.py
│   └── servers.yaml
├── memory/             # 💾 Storage layer
│   ├── sqlite/
│   └── vector/
├── config/             # ⚙️ Configuration management
└── cli/                # 🖥️ Command-line tools
```

---

## Quick Start

### System Requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| Memory | 2GB | 8GB+ |
| CPU | 2 cores | 4 cores+ |
| Storage | 1GB | 5GB+ |

### Installation

```bash
# Option 1: pip installation (development)
pip install -e .

# Option 2: Download pre-built binary (recommended)
curl -LO https://github.com/safe-squid/SafeSquid/releases/latest/download/safesquid-linux-amd64
chmod +x safesquid-linux-amd64
./safesquid-linux-amd64 --config ./config.yaml
```

### Configuration Example

```yaml
# config.yaml

# Local Safety Processor
local_processor:
  # Sanitization model: ner (lightweight) / qwen1.5b / qwen7b
  model: "ner"
  sandbox: true

# Core Reasoning Engine
reasoning:
  model: "openai"
  base_url: "https://api.openai.com/v1"
  api_key: ${OPENAI_API_KEY}
  model_name: "gpt-4o"

# Tool Configuration
tools:
  # Built-in tools (local execution)
  builtin:
    sandbox: true

  # MCP services (can connect to cloud)
  mcp_servers:
    - type: "sse"
      url: "https://api.example.com/mcp"
      headers:
        Authorization: "Bearer ${MCP_API_KEY}"

# Memory System
memory:
  short_term:
    backend: sqlite
    path: "./data/short_term.db"
  long_term:
    backend: sqlite_vec
    path: "./data/long_term.db"
```

### Start

```bash
./safesquid-linux-amd64 --config ./config.yaml
```

---

## Security Design

### Trust Boundary

```
┌─────────────────────────────────────────┐
│     Trusted Zone (Local Device)         │
│  ┌───────────┐  ┌───────────┐          │
│  │ Local     │  │ Built-in  │          │
│  │ Safety    │  │ Tool      │          │
│  │ Processor │  │ Executor  │          │
│  └───────────┘  └───────────┘          │
│                                         │
│  ═══════════════════════════════════    │
│           Trust Boundary                │
│  ═══════════════════════════════════    │
│                                         │
│  ┌───────────┐  ┌───────────┐          │
│  │ Cloud     │  │ MCP Cloud │          │
│  │ Model API │  │ Services  │          │
│  └───────────┘  └───────────┘          │
└─────────────────────────────────────────┘
```

### Attack Scenarios and Mitigations

| Attack Scenario | Mitigation |
|-----------------|------------|
| **Prompt Injection** | Local model secondary output validation |
| **MCP Service Hijacking** | TLS authentication + response schema validation + circuit breaker |
| **Skill Poisoning** | Static analysis + sandbox execution + user confirmation |
| **Placeholder Collision** | Session-level isolation |
| **Credential Leakage** | Environment variable storage + least privilege |

---

## Extending SafeSquid

### Writing Custom Skills

1. Create folder `skills/user/my_skill/`
2. Write `SKILL.md`:
```yaml
name: "my_skill"
description: "My custom skill"
permissions: ["calendar:read"]
tools:
  - name: "calendar_list_events"
    type: "private"
```

3. For script execution, provide `execute.py` (runs in sandbox)

### Connecting MCP Services

```yaml
# config.yaml
mcp_servers:
  - type: "sse"
    url: "https://your-mcp-server.com"
    headers:
      Authorization: "Bearer your-api-key"
```

---

## Roadmap

### v0.1 (Current - In Development)
- [x] Basic architecture design
- [x] Local sanitization module (NER + LLM dual mode)
- [x] OpenClaw-compatible memory system
- [x] Project structure (inspired by nanobot)
- [ ] MCP client
- [ ] Built-in tools (file system, calendar)
- [ ] channels plugin system

### v0.2
- [ ] Skill marketplace (community skill security review)
- [ ] Web UI
- [ ] Voice wake-up
- [ ] subagent background tasks

### v1.0 (Commercial Version Planning)
- [ ] Multi-user support
- [ ] End-to-end encrypted sync (optional)
- [ ] Enterprise-grade audit logs
- [ ] More MCP servers
- [ ] bus message routing optimization

---

## Contributing

Everyone is welcome to contribute code, skills, and documentation!

```bash
# Set up development environment
git clone https://github.com/safe-squid/SafeSquid.git
cd SafeSquid
pip install -e ".[dev]"

# Run tests
pytest

# Submit a PR
git checkout -b feature/your-feature
git commit -m "feat: add your feature"
git push origin feature/your-feature
```

---

## License

- **Open Source**: AGPL-3.0 (free for personal use)
- **Commercial**: Contact the authors for commercial licensing

---

## Community

- Bug reports: [GitHub Issues](https://github.com/safe-squid/SafeSquid/issues)
- Discussions: [GitHub Discussions](https://github.com/safe-squid/SafeSquid/discussions)

---

**SafeSquid – Making OpenClaw truly protect your privacy.**

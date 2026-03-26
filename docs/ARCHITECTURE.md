# Architecture Overview

This document provides a comprehensive overview of the SafeSquid architecture.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                            SafeSquid Architecture                        │
└─────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────┐
│  Input Layer (Channels)                                                 │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │   Console   │  │     Web     │  │  WebSocket  │  │    HTTP     │    │
│  │   Channel   │  │   Channel   │  │   Channel   │  │   Channel   │    │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘    │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  Privacy Layer (Processor)                                              │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  Sanitizer          │  PlaceholderMapper    │  Restorer          │  │
│  │  - NER Detection    │  - Session Isolation  │  - Pre-MCP Restore │  │
│  │  - Regex Fallback   │  - TTL Expiration     │  - Post-MCP Re-san │  │
│  └───────────────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  Interceptor          │  AuditLogger                             │  │
│  │  - Outbound Restore   │  - Operation Logging                     │  │
│  │  - Inbound Sanitize   │  - Compliance Reports                    │  │
│  └───────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  Reasoning Layer (Agent)                                                │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  AgentLoop (LangGraph ReAct)                                      │  │
│  │  - Prompt Building           - Tool Selection                     │  │
│  │  - Reasoning Loop            - Response Generation                │  │
│  └───────────────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  MemoryManager         │  SubagentPool                            │  │
│  │  - Short-term Memory   │  - Background Tasks                      │  │
│  │  - Long-term Memory    │  - Parallel Execution                    │  │
│  │  - User Profile        │  - Task Scheduling                       │  │
│  └───────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    ▼                               ▼
┌─────────────────────────┐           ┌─────────────────────────┐
│  Tool Layer             │           │  Integration Layer      │
│  ┌───────────────────┐  │           │  ┌───────────────────┐  │
│  │  Built-in Tools   │  │           │  │  MCP Client       │  │
│  │  - File System    │  │           │  │  - Stdio Transport│  │
│  │  - Search         │  │           │  │  - SSE Transport  │  │
│  │  - Calculator     │  │           │  │  - Server Mgmt    │  │
│  │  - System Utils   │  │           │  └───────────────────┘  │
│  └───────────────────┘  │           └─────────────────────────┘
└─────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  Support Services                                                       │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │  Bus (Msg)  │  │   Cron      │  │  Heartbeat  │  │   Session   │    │
│  │  Routing    │  │  Scheduler  │  │  Wake-up    │  │  Manager    │    │
│  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘    │
│  ┌─────────────┐  ┌─────────────┐                                       │
│  │   Skills    │  │  Providers  │                                       │
│  │   Loader    │  │  (LLM)      │                                       │
│  └─────────────┘  └─────────────┘                                       │
└─────────────────────────────────────────────────────────────────────────┘
```

## Module Descriptions

### Channels (`safesquid/channels/`)

Communication interfaces for user interaction.

| Channel | Purpose | Transport |
|---------|---------|-----------|
| `ConsoleChannel` | CLI interaction | stdin/stdout |
| `WebChannel` | Web interface | HTTP/WebSocket |
| `WebSocketChannel` | Real-time web | WebSocket |
| `HTTPChannel` | Request/response | HTTP |

**Key Features:**
- Unified processing pipeline (sanitize → process → restore)
- Session management
- Error handling hooks

### Processor (`safesquid/processor/`)

Privacy protection layer.

| Component | Purpose |
|-----------|---------|
| `Sanitizer` | Detect and replace sensitive data |
| `PlaceholderMapper` | Manage placeholder mappings |
| `PlaceholderRestorer` | Restore placeholders for external calls |
| `ServiceInterceptor` | Intercept MCP traffic |
| `AuditLogger` | Log all operations |

**Key Features:**
- Multiple NER modes (BERT, Qwen)
- Session isolation
- TTL-based expiration
- Secondary sanitization

### Agent (`safesquid/agent/`)

Core reasoning engine.

| Component | Purpose |
|-----------|---------|
| `AgentLoop` | LangGraph ReAct loop |
| `ContextBuilder` | Build prompts with context |
| `MemoryManager` | Manage multi-layer memory |
| `Subagent` | Background task execution |

**Key Features:**
- ReAct reasoning pattern
- Tool calling support
- Memory integration
- Parallel subagents

### Memory (`safesquid/memory/`)

Persistent storage layer.

| Backend | Purpose |
|---------|---------|
| `SQLiteMemory` | Short-term memory, profiles |
| `VectorMemory` | Long-term semantic memory |

**Key Features:**
- OpenClaw-compatible design
- Vector similarity search
- Efficient indexing

### MCP (`safesquid/mcp/`)

Model Context Protocol integration.

| Component | Purpose |
|-----------|---------|
| `MCPClient` | Connect to MCP servers |
| `MCPServer` | Server configuration |

**Key Features:**
- Stdio transport (local servers)
- SSE transport (cloud services)
- JSON-RPC 2.0 protocol

### Tools (`safesquid/tools/`)

Built-in tools for local execution.

| Category | Tools |
|----------|-------|
| File System | read, write, delete, list, move, copy |
| Search | file search, text search |
| System | command execution, environment |
| Utility | calculator, JSON, hash, base64 |

**Key Features:**
- Sandbox execution
- Path validation
- Resource limits

### Bus (`safesquid/bus/`)

Message routing system.

| Component | Purpose |
|-----------|---------|
| `MessageBus` | Pub/sub message routing |
| `EventBus` | Simple event notifications |

**Key Features:**
- Typed messages
- Correlation tracking
- Request/response pattern

### Cron (`safesquid/cron/`)

Scheduled task system.

| Component | Purpose |
|-----------|---------|
| `CronScheduler` | Task scheduling |
| `CronParser` | Cron expression parsing |

**Key Features:**
- Cron expression support
- Duration-based intervals
- Retry on failure

### Heartbeat (`safesquid/heartbeat/`)

Active wake-up system.

| Component | Purpose |
|-----------|---------|
| `HeartbeatManager` | Periodic signals |
| `WakeupScheduler` | One-time/periodic wake-ups |

**Key Features:**
- Configurable intervals
- Multiple listeners
- Async dispatch

### Session (`safesquid/session/`)

Session management.

| Component | Purpose |
|-----------|---------|
| `SessionManager` | Session lifecycle |
| `Session` | Session data |

**Key Features:**
- Idle timeout detection
- User association
- Metadata storage

### Skills (`safesquid/skills/`)

Skill loading system.

| Component | Purpose |
|-----------|---------|
| `SkillLoader` | Load skills from directories |
| `SkillManifest` | Skill definition (SKILL.md) |

**Key Features:**
- Built-in/community/user skills
- Tool extraction
- Permission system

### Providers (`safesquid/providers/`)

LLM provider integration.

| Provider | Purpose |
|----------|---------|
| `OpenAIProvider` | OpenAI-compatible APIs |

**Key Features:**
- OpenAI, vLLM, Ollama support
- Chat and completion APIs
- Configurable parameters

## Data Flow

### User Request Flow

```
1. User Input (Channel)
   ↓
2. Sanitizer (detect & replace sensitive data)
   ↓
3. PlaceholderMapper (store mappings)
   ↓
4. AgentLoop (process with LLM)
   ↓
5. Tool Execution (if needed)
   ├─→ Built-in Tools (local)
   └─→ MCP Tools (restore → call → sanitize)
   ↓
6. Response Generation
   ↓
7. PlaceholderRestorer (restore for user)
   ↓
8. Channel Output
```

### MCP Tool Call Flow

```
1. Agent decides to call MCP tool
   ↓
2. Interceptor.intercept_outbound()
   ├─→ Detect placeholders in arguments
   ├─→ Restore to real values
   └─→ Log restoration
   ↓
3. MCP Client calls server
   ├─→ Stdio: JSON-RPC via subprocess
   └─→ SSE: HTTP POST
   ↓
4. Interceptor.intercept_inbound()
   ├─→ Receive result
   ├─→ Secondary sanitization
   └─→ Log sanitization
   ↓
5. Return to AgentLoop
```

## Configuration

### Configuration File Structure

```yaml
# config.yaml

# Local Safety Processor
local_processor:
  model: "ner"           # ner | qwen1.5b | qwen7b
  sandbox: true

# Reasoning Engine
reasoning:
  model: "openai"
  base_url: "https://api.openai.com/v1"
  api_key: ${OPENAI_API_KEY}
  model_name: "gpt-4o"

# Memory System
memory:
  short_term:
    backend: "sqlite"
    path: "./data/short_term.db"
  long_term:
    backend: "sqlite_vec"
    path: "./data/long_term.db"

# MCP Servers
mcp_servers:
  - name: github
    transport: stdio
    command: npx
    args: ["-y", "@modelcontextprotocol/server-github"]
    env:
      GITHUB_TOKEN: ${GITHUB_TOKEN}

# Audit Log
audit:
  enabled: true
  path: "./data/audit.db"
```

### Environment Variables

| Variable | Purpose |
|----------|---------|
| `OPENAI_API_KEY` | OpenAI API key |
| `MCP_API_KEY` | MCP service authentication |
| `GITHUB_TOKEN` | GitHub MCP server token |

## Security Model

### Trust Boundaries

```
┌─────────────────────────────────────────┐
│     Trusted Zone (Local Device)         │
│                                         │
│  ✓ Sanitizer                            │
│  ✓ PlaceholderMapper                    │
│  ✓ Built-in Tools                       │
│  ✓ Memory (SQLite)                      │
│                                         │
│  ═══════════════════════════════════    │
│           Trust Boundary                │
│  ═══════════════════════════════════    │
│                                         │
│  ⚠ Cloud LLM (OpenAI, vLLM, Ollama)    │
│  ⚠ MCP Services (external APIs)         │
└─────────────────────────────────────────┘
```

### Security Measures

1. **Data Minimization**: Only send necessary data to cloud
2. **Placeholder Isolation**: Session-level mapping isolation
3. **Audit Trail**: All operations logged
4. **Sandbox Execution**: Restricted tool execution
5. **Input Validation**: All inputs validated before processing

## Extension Points

### Custom Channels

```python
from safesquid.channels import Channel, Message

class CustomChannel(Channel):
    async def receive(self) -> Message:
        # Implement receive logic
        pass

    async def send(self, message: str) -> None:
        # Implement send logic
        pass
```

### Custom Skills

Create `skills/user/my_skill/SKILL.md`:

```yaml
name: "my_skill"
description: "My custom skill"
permissions: ["calendar:read"]
tools:
  - name: "calendar_list_events"
    type: "private"
```

### Custom Tools

```python
from safesquid.tools import register_tool

@register_tool
async def my_custom_tool(param: str) -> str:
    """My custom tool description."""
    return f"Result: {param}"
```

## Performance Considerations

### Latency Budget

| Component | Target Latency |
|-----------|---------------|
| Sanitization (NER) | <100ms |
| Sanitization (Qwen) | <500ms |
| Placeholder Mapping | <10ms |
| Memory Operations | <50ms |
| Tool Execution | <5s |
| LLM Response | <10s |

### Optimization Strategies

1. **Use NER mode** for high-throughput scenarios
2. **Enable persistence** for placeholder mappings (Redis)
3. **Pool MCP connections** for repeated calls
4. **Cache frequent tool results**
5. **Use subagents** for parallel background tasks

## Monitoring

### Key Metrics

- Sanitization rate (entities/minute)
- Placeholder count per session
- Tool execution success rate
- MCP call latency
- Memory usage

### Audit Log Queries

```python
from safesquid.processor import AuditLogger

audit = AuditLogger("./data/audit.db")

# Query by session
logs = audit.query(session_id="sess_123")

# Query by operation
logs = audit.query(operation="sanitize")

# Export for analysis
audit.export("audit_export.jsonl")
```

## Troubleshooting

### Common Issues

| Issue | Cause | Solution |
|-------|-------|----------|
| High latency | LLM mode selected | Switch to NER mode |
| Placeholders not restoring | Session mismatch | Check session_id consistency |
| MCP connection failed | Server not running | Verify server configuration |
| Memory growth | TTL too long | Reduce mapper TTL |

### Debug Mode

Enable debug logging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

## Future Roadmap

### v0.2 (Planned)
- [ ] Web UI dashboard
- [ ] Voice wake-up support
- [ ] Skill marketplace
- [ ] Enhanced vector search (sqlite-vec)

### v1.0 (Planned)
- [ ] Multi-user support
- [ ] End-to-end encrypted sync
- [ ] Enterprise audit features
- [ ] Advanced bus routing

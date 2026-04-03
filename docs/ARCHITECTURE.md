# Architecture Overview

This document provides a comprehensive overview of the SafeSquid architecture.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                            SafeSquid Architecture                        │
└─────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────┐
│  Input Layer (Channels) - Streaming Support                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐    │
│  │   Console   │  │  WebSocket  │  │  HTTP SSE   │  │    HTTP     │    │
│  │   Channel   │  │   Channel   │  │   Channel   │  │   Channel   │    │
│  │ (打字机效果) │  │ (实时推送)   │  │ (SSE 流)     │  │  (同步)     │    │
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
│  │  - Multi-mode NER   │  - PlaceholderContext │  - RestorationCtx  │  │
│  └───────────────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  Interceptor          │  AuditLogger        │  ToolExecutor      │  │
│  │  - ServiceInterceptor │  - Operation Logging │  - Sandbox Exec   │  │
│  │  - MCPInterceptor     │  - Compliance Reports│  - Auto-restore   │  │
│  └───────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  Reasoning Layer (Agent)                                                │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  AgentLoop (标准模式)              │  StreamingAgentLoop (流式)   │  │
│  │  - LangGraph ReAct               │  - Real-time token streaming  │  │
│  │  - Complete response             │  - Gemini CLI mode display    │  │
│  └───────────────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  ContextBuilder         │  TaskOrchestrator   │  MemoryManager    │  │
│  │  - Prompt Building      │  - Task Decomposition│  - Multi-layer   │  │
│  │  - Token Budget Mgmt    │  - Result Aggregation│  - Session Ctx   │  │
│  └───────────────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  SessionAwareSubagentPool     │  SkillsLoader                     │  │
│  │  - Session-isolated tasks    │  - Skill Discovery                │  │
│  │  - Specialization support    │  - Permission Mgmt                │  │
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
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                     │
│  │   Skills    │  │  Providers  │  │   Storage   │                     │
│  │   Loader    │  │  (LLM)      │  │  (SQLite)   │                     │
│  └─────────────┘  └─────────────┘  └─────────────┘                     │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  Stream Event System (core/stream.py)                                   │
│  ┌───────────────────────────────────────────────────────────────────┐  │
│  │  Visible Events (visible=True)         Hidden Events (visible=F)  │  │
│  │  • STATUS: "正在思考...", "正在执行..."  • THOUGHT: 推理过程        │  │
│  │  • TOOL_CALL: 工具调用信息              • OBSERVATION: 详细输出    │  │
│  │  • TOOL_PROGRESS: 进度更新             • DONE: 完成标记           │  │
│  │  • TOOL_RESULT: 结果摘要               • ERROR: 错误事件          │  │
│  │  • TOKEN: LLM token 输出 (打字机效果)                               │  │
│  └───────────────────────────────────────────────────────────────────┐  │
│  │  StreamEvent: type, data, session_id, visible, timestamp, ...     │  │
│  │  StreamResponse: Async iterator + full response collection        │  │
│  └───────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
```

## Module Descriptions

### Channels (`safesquid/channels/`)

Communication interfaces for user interaction with streaming support.

| Channel | Purpose | Transport | Streaming |
|---------|---------|-----------|-----------|
| `ConsoleChannel` | CLI interaction | stdin/stdout | ✅ Typewriter effect |
| `WebChannel` | Web interface base | HTTP/WebSocket | Base class |
| `WebSocketChannel` | Real-time web | WebSocket | ✅ Real-time push |
| `HTTPSSEChannel` | Server-Sent Events | HTTP SSE | ✅ SSE streaming |
| `HTTPChannel` | Request/response | HTTP | ❌ Synchronous |

**Key Features:**
- Unified processing pipeline (sanitize → process → restore)
- Session management with isolation
- Streaming response support (Gemini CLI mode)
- Event visibility filtering (hide reasoning thoughts)

**Streaming Events:**
```python
# Console/WebSocket/SSE all support these event types:
- STATUS: "正在思考...", "正在执行..."
- TOOL_CALL: {"tool_name": "web_search", "arguments": {...}}
- TOOL_PROGRESS: {"progress": 50, "message": "处理中..."}
- TOOL_RESULT: {"summary": "搜索完成"}
- TOKEN: Individual tokens for typewriter effect
- DONE: Stream complete marker
```

### Processor (`safesquid/processor/`)

Privacy protection layer with sanitization and placeholder management.

| Component | Purpose |
|-----------|---------|
| `Sanitizer` | Detect and replace sensitive data (NER + regex) |
| `PlaceholderMapper` | Manage placeholder mappings with TTL |
| `PlaceholderContext` | Encapsulate session-level placeholder context |
| `PlaceholderRestorer` | Restore placeholders for external calls |
| `RestorationContext` | Context manager for temporary restoration |
| `ServiceInterceptor` | Intercept service traffic (outbound restore, inbound sanitize) |
| `MCPInterceptor` | MCP-specific interceptor implementation |
| `ToolExecutor` | Execute built-in tools with auto-restore |
| `AuditLogger` | Log all sanitization/restoration operations |

**Key Features:**
- Multiple NER modes: `ner` (BERT), `qwen1.5b`, `qwen7b`
- Session isolation for placeholder mappings
- TTL-based expiration (default: 30 minutes)
- Secondary sanitization for external service outputs
- Interceptor pattern for automatic placeholder handling

**Sanitization Flow:**
```
User Input → Sanitizer (NER + Regex) → PlaceholderMapper → Sanitized Output
                                           ↓
                                    Session Storage
                                    (TTL expiration)
```

**Restoration Flow (for MCP calls):**
```
Agent Tool Call → Interceptor.intercept_outbound() → Restore Placeholders → MCP Server
                                                              ↓
 MCP Response → Interceptor.intercept_inbound() → Secondary Sanitize → Agent
```

### Agent (`safesquid/agent/`)

Core reasoning engine with standard and streaming modes.

| Component | Purpose |
|-----------|---------|
| `AgentLoop` | Standard LangGraph ReAct loop (complete response) |
| `StreamingAgentLoop` | Streaming ReAct loop with Gemini CLI mode |
| `ContextBuilder` | Build prompts with context and token budget |
| `MemoryManager` | Manage multi-layer memory (short/long-term) |
| `SessionContext` | Session-level context storage |
| `Subagent` | Background task execution |
| `SubagentSpecialization` | Task type specialization config |
| `SessionAwareSubagentPool` | Session-isolated subagent task pool |
| `TaskOrchestrator` | Multi-step task decomposition and aggregation |
| `SkillsLoader` | Load skills from directories |

**Key Features:**
- ReAct reasoning pattern (Thought → Action → Observation)
- Tool calling with max iteration limits
- Memory integration for context retrieval
- Streaming response with event visibility control
- Task orchestration for complex multi-step goals
- Session-aware subagent isolation

**Standard vs Streaming Mode:**
| Mode | Class | Output | Use Case |
|------|-------|--------|----------|
| Standard | `AgentLoop` | Complete response | Batch processing, API calls |
| Streaming | `StreamingAgentLoop` | Token-by-token | CLI, Web UI, real-time feedback |

**Streaming Event Visibility (Gemini CLI Mode):**
| Event Type | Visible | Description |
|------------|---------|-------------|
| `STATUS` | ✅ | "正在思考...", "正在执行..." |
| `TOOL_CALL` | ✅ | Tool name and arguments |
| `TOOL_PROGRESS` | ✅ | Progress percentage and message |
| `TOOL_RESULT` | ✅ | Summary only |
| `TOKEN` | ✅ | LLM output tokens (typewriter) |
| `THOUGHT` | ❌ | Reasoning process (hidden) |
| `OBSERVATION` | ❌ | Detailed tool output (hidden) |
| `DONE` | ❌ | Completion marker (internal) |

### Memory (`safesquid/memory/`)

Persistent storage layer with OpenClaw-compatible design.

| Backend | Purpose |
|---------|---------|
| `SQLiteMemory` | Short-term memory, user profiles, interaction history |
| `VectorMemory` | Long-term semantic memory with vector similarity search |

**Key Features:**
- OpenClaw-compatible six-layer memory design
- Vector similarity search for long-term retrieval
- Efficient indexing with SQLite
- Session context isolation

**Memory Layers:**
| Layer | Storage | Purpose |
|-------|---------|---------|
| Short-term | SQLite | Conversation history, recent context |
| Long-term | Vector DB | Semantic memory, knowledge retrieval |
| User Profile | SQLite + JSON | User preferences, settings |
| Knowledge Base | Files + Vector | Document storage, indexed retrieval |
| Interaction History | SQLite | Past interactions, learning data |
| Preference Learning | SQLite counters | Behavior patterns, frequency stats |

### MCP (`safesquid/mcp/`)

Model Context Protocol integration.

| Component | Purpose |
|-----------|---------|
| `MCPClient` | Connect to MCP servers with stdio/SSE transport |
| `MCPServer` | Server configuration and management |

**Key Features:**
- Stdio transport for local servers (subprocess communication)
- SSE transport for cloud services (HTTP streaming)
- JSON-RPC 2.0 protocol compliance
- Automatic placeholder restoration before MCP calls
- Secondary sanitization of MCP responses

### Core (`safesquid/core/`)

Streaming core types and utilities.

| Component | Purpose |
|-----------|---------|
| `StreamEvent` | Event wrapper with type, data, visibility, timestamp |
| `StreamEventType` | Event type enumeration (STATUS, TOKEN, TOOL_CALL, etc.) |
| `StreamResponse` | Async iterator with full response collection |
| `StreamingProvider` | Protocol for LLM providers with streaming support |

**Key Features:**
- Gemini CLI mode event visibility control
- Event helper functions (status_event, token_event, etc.)
- Async iteration with response collection
- Session-isolated event streaming

### Storage (`safesquid/storage/`)

Abstract storage backend with persistence support.

| Component | Purpose |
|-----------|---------|
| `StorageBackend` | Abstract base class for storage implementations |
| `SQLiteStorage` | SQLite implementation with TTL support |

**Key Features:**
- Async operations support
- TTL-based automatic cleanup
- Encryption-ready design
- Used by PlaceholderMapper for persistence

### Context (`safesquid/context/`)

Token window management for LLM prompts.

| Component | Purpose |
|-----------|---------|
| `ContextManager` | Build prompts within token budget |
| `TokenBudget` | Token allocation per model type |
| `TokenCounter` | Token counting with tiktoken fallback |

**Key Features:**
- Model-specific token budgets (GPT-4, GPT-3.5, etc.)
- Intelligent message truncation (recent-first retention)
- Optional summarization for older messages
- Prevents context window overflow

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

### User Request Flow (Standard Mode)

```
1. User Input (Channel)
   ↓
2. Sanitizer (detect & replace sensitive data)
   ↓
3. PlaceholderMapper (store mappings with TTL)
   ↓
4. AgentLoop (process with LLM)
   ↓
5. Tool Execution (if needed)
   ├─→ Built-in Tools (local sandbox)
   └─→ MCP Tools (restore → call → sanitize)
   ↓
6. Response Generation
   ↓
7. PlaceholderRestorer (restore for user output)
   ↓
8. Channel Output (complete response)
```

### User Request Flow (Streaming Mode)

```
1. User Input (Channel)
   ↓
2. Sanitizer → PlaceholderMapper
   ↓
3. StreamingAgentLoop.run_stream()
   ↓
4. Async Event Stream:
   ├─→ yield STATUS("正在思考...")
   ├─→ yield TOKEN("H") → Channel displays
   ├─→ yield TOKEN("e") → Channel displays
   ├─→ yield TOKEN("l") → Channel displays
   ├─→ yield TOKEN("l") → Channel displays
   ├─→ yield TOKEN("o") → Channel displays
   ├─→ yield TOOL_CALL(...) → Channel shows tool
   ├─→ yield STATUS("正在执行...")
   ├─→ yield TOOL_RESULT("完成")
   ├─→ yield TOKEN(" ") → Channel displays
   └─→ yield DONE() → Stream complete
   ↓
5. Channel filters by visibility:
   - Shows: STATUS, TOOL_CALL, TOOL_RESULT, TOKEN
   - Hides: THOUGHT, OBSERVATION, DONE
```

### MCP Tool Call Flow

```
1. Agent decides to call MCP tool
   ↓
2. Interceptor.intercept_outbound()
   ├─→ Detect placeholders in arguments
   ├─→ Restore to real values
   └─→ Log restoration for audit
   ↓
3. MCP Client calls server
   ├─→ Stdio: JSON-RPC via subprocess
   └─→ SSE: HTTP POST
   ↓
4. Interceptor.intercept_inbound()
   ├─→ Receive result
   ├─→ Secondary sanitization (detect new sensitive data)
   └─→ Log sanitization
   ↓
5. Return to AgentLoop (with sanitized result)
```

### Streaming Event Flow (Gemini CLI Mode)

```
┌─────────────────────────────────────────────────────────────┐
│  StreamingAgentLoop                                         │
│                                                             │
│  for iteration in range(max_iterations):                    │
│    # REASON phase                                           │
│    async for token in llm_provider.chat_stream(messages):   │
│      yield StreamEvent(TOKEN, token, visible=True)          │
│                                                             │
│    # ACTION phase                                           │
│    if tool_call_detected:                                   │
│      yield StreamEvent(TOOL_CALL, tool_info, visible=True)  │
│      yield StreamEvent(STATUS, "执行中...", visible=True)   │
│      result = await tool_executor.execute()                 │
│      yield StreamEvent(TOOL_RESULT, summary, visible=True)  │
│                                                             │
│    # HIDDEN: thought, observation logged but not yielded    │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│  Channel (Console/WebSocket/SSE)                            │
│                                                             │
│  async for event in agent.run_stream():                     │
│    if not event.visible:                                    │
│      continue  # Skip THOUGHT, OBSERVATION, DONE            │
│                                                             │
│    if event.type == STATUS:     update_status(event.data)   │
│    if event.type == TOOL_CALL:  show_tool(event.data)       │
│    if event.type == TOKEN:      print(event.data, end="")   │
│    if event.type == TOOL_RESULT: show_summary(event.data)   │
└─────────────────────────────────────────────────────────────┘
```

## Streaming Architecture

### Overview

SafeSquid implements a **Gemini CLI-style streaming architecture** that provides real-time feedback to users while hiding internal reasoning processes.

### Event Types and Visibility

| Event Type | Visible | Description | Example |
|------------|---------|-------------|---------|
| `STATUS` | ✅ | Status indicators | "正在思考...", "正在执行..." |
| `TOOL_CALL` | ✅ | Tool invocation | `{"tool_name": "search", ...}` |
| `TOOL_PROGRESS` | ✅ | Progress updates | `{"progress": 50, ...}` |
| `TOOL_RESULT` | ✅ | Result summary | "搜索完成" |
| `TOKEN` | ✅ | LLM output tokens | "Hello", " ", "world" |
| `THOUGHT` | ❌ | Reasoning process | (hidden for privacy) |
| `OBSERVATION` | ❌ | Detailed tool output | (hidden for clarity) |
| `DONE` | ❌ | Completion marker | (internal signal) |
| `ERROR` | ⚠️ | Error events | (visible if user-facing) |

### Channel Implementations

#### ConsoleChannel (CLI with Typewriter Effect)

```python
from safesquid.channels.console import ConsoleChannel

channel = ConsoleChannel(
    sanitizer=sanitizer,
    mapper=mapper,
    agent=streaming_agent,  # StreamingAgentLoop instance
)

# Output example:
# Assistant: ⚙ 正在思考...
#            🔧 调用工具：web_search
#            ✅ web_search 完成
#            今天的天气是晴朗... (typewriter effect)
```

#### WebSocketChannel (Real-time Push)

```python
from safesquid.channels.web import WebSocketChannel

channel = WebSocketChannel(
    sanitizer=sanitizer,
    mapper=mapper,
    agent=streaming_agent,
    websocket=websocket,
)

# WebSocket message format:
# {"type": "status", "status": "正在思考...", "session_id": "sess_1"}
# {"type": "tool_call", "tool_name": "search", "arguments": {...}}
# {"type": "token", "token": "H", "session_id": "sess_1"}
# {"type": "done", "session_id": "sess_1"}
```

#### HTTPSSEChannel (Server-Sent Events)

```python
from safesquid.channels.http_sse import setup_sse_route

setup_sse_route(app, sanitizer, mapper, agent, path="/chat/stream")

# SSE format:
# event: status
# data: {"data": "正在思考...", "session_id": "sess_1"}
#
# event: token
# data: {"data": "H", "session_id": "sess_1"}
```

### StreamingAgentLoop Architecture

```python
class StreamingAgentLoop:
    async def run_stream(self, user_input, session_id):
        # Load session context
        yield status_event("正在思考...", session_id)

        # Build messages with context
        messages = self._build_messages(user_input, session_context)

        # ReAct loop
        for iteration in range(self.max_iterations):
            # REASON: Stream LLM response token by token
            async for token in self.llm_provider.chat_stream(messages):
                yield token_event(token, session_id)  # Typewriter effect

            # ACTION: Handle tool calls
            if tool_call_detected:
                yield tool_call_event(tool_name, arguments, session_id)
                yield status_event(f"正在执行 {tool_name}...", session_id)

                result = await self.tool_executor.execute(tool_name, **arguments)

                yield tool_result_event(f"{tool_name} 完成", session_id)

        yield done_event(session_id)
```

### Event Visibility Filtering

```python
# In Channel implementations:
async for event in self.agent.run_stream(user_input, session_id):
    # Skip hidden events (THOUGHT, OBSERVATION, DONE)
    if not event.visible:
        continue

    # Handle visible events
    if event.type == StreamEventType.STATUS:
        update_status_display(event.data)
    elif event.type == StreamEventType.TOKEN:
        print(event.data, end="", flush=True)  # Typewriter
    elif event.type == StreamEventType.TOOL_CALL:
        show_tool_indicator(event.data)
```

### Benefits of Streaming Architecture

1. **Real-time Feedback**: Users see progress immediately, not just final result
2. **Transparency**: Tool calls are visible, building trust
3. **Privacy**: Reasoning thoughts are hidden from output
4. **Better UX**: Typewriter effect feels more natural and engaging
5. **Error Handling**: Errors can be shown as they occur

### Configuration

Add streaming config to `config.yaml`:

```yaml
streaming:
  enabled: true
  display_mode: "gemini_cli"  # gemini_cli | verbose | silent

  # Visible events
  visible_events:
    - status
    - tool_call
    - tool_progress
    - token
    - tool_result

  # Performance
  token_buffer_size: 1  # Stream token-by-token
  status_update_interval: 0.5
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

# Streaming Response Implementation Guide

## Overview

SafeSquid now supports **Gemini CLI mode** streaming responses with:
- Real-time token streaming (typewriter effect)
- Tool call visibility
- Progress indicators
- Hidden reasoning thoughts (privacy-preserving)

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Streaming Architecture                   │
└─────────────────────────────────────────────────────────────┘

User Input
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  Channel Layer                                              │
│  - ConsoleChannel (CLI with typewriter)                    │
│  - WebSocketChannel (real-time web)                        │
│  - HTTPSSEChannel (Server-Sent Events)                     │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  StreamingAgentLoop                                         │
│  - ReAct loop with streaming                                │
│  - Gemini CLI visibility filtering                          │
│  - Tool call/output handling                                │
└─────────────────────────────────────────────────────────────┘
    │
    ▼
┌─────────────────────────────────────────────────────────────┐
│  LLM Provider (OpenAI with streaming)                       │
│  - chat_stream() method                                     │
│  - Token-by-token yielding                                  │
└─────────────────────────────────────────────────────────────┘
```

## Event Types (Gemini CLI Mode)

| Event Type | Visible | Description | Example |
|------------|---------|-------------|---------|
| `status` | ✅ | Status indicators | "正在思考...", "正在执行..." |
| `tool_call` | ✅ | Tool invocation | `{"tool_name": "search", ...}` |
| `tool_progress` | ✅ | Progress updates | `{"progress": 50, ...}` |
| `tool_result` | ✅ | Result summary | "搜索完成" |
| `token` | ✅ | LLM output tokens | "Hello", " ", "world" |
| `thought` | ❌ | Reasoning process | (hidden) |
| `observation` | ❌ | Detailed output | (hidden) |
| `done` | ❌ | Completion marker | (internal) |

## Quick Start

### 1. Console (CLI) Usage

```python
from safesquid.channels.console import ConsoleChannel

# Create channel with streaming support
channel = ConsoleChannel(
    sanitizer=sanitizer,
    mapper=mapper,
    agent=streaming_agent,  # StreamingAgentLoop instance
)

# Run with streaming (typewriter effect)
await channel.run_loop()
```

**Output example:**
```
Assistant: ⚙ 正在思考...
           🔧 调用工具：web_search
           ✅ web_search 完成
           
           今天的天气是晴朗，气温 25 度... (逐字输出)
```

### 2. WebSocket Usage

```python
from safesquid.channels.web import WebSocketChannel

channel = WebSocketChannel(
    sanitizer=sanitizer,
    mapper=mapper,
    agent=streaming_agent,
    websocket=websocket,
)

# Messages are streamed via WebSocket
# Frontend receives events in real-time
```

**Frontend example (JavaScript):**
```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

ws.onmessage = (event) => {
    const msg = JSON.parse(event.data);
    
    switch (msg.type) {
        case 'status':
            updateStatus(msg.status);
            break;
        case 'token':
            appendToken(msg.token);  // Typewriter effect
            break;
        case 'tool_call':
            showToolCall(msg.tool_name);
            break;
        case 'done':
            streamingComplete();
            break;
    }
};
```

### 3. HTTP SSE Usage

```python
from fastapi import FastAPI
from safesquid.channels.http_sse import setup_sse_route

app = FastAPI()

# Set up SSE streaming route
setup_sse_route(app, sanitizer, mapper, streaming_agent, path="/chat/stream")
```

**Frontend example (JavaScript):**
```javascript
const response = await fetch('/chat/stream', {
    method: 'POST',
    body: JSON.stringify({ text: 'Hello' }),
});

const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    
    const chunk = decoder.decode(value);
    // Parse SSE events and update UI
}
```

## Configuration

Add to `config.yaml`:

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
  
  # Hidden events
  hidden_events:
    - thought
    - observation
  
  # Performance
  token_buffer_size: 1
  status_update_interval: 0.5
```

## API Reference

### StreamEvent

```python
from safesquid.core.stream import StreamEvent, StreamEventType

event = StreamEvent(
    type=StreamEventType.STATUS,
    data="正在思考...",
    session_id="sess_123",
    visible=True,
)
```

### StreamingAgentLoop

```python
from safesquid.agent.loop_streaming import StreamingAgentLoop

agent = StreamingAgentLoop(
    llm_provider=openai_provider.chat_stream,
    memory_manager=memory,
    tool_executor=tools,
)

async for event in agent.run_stream("Hello", "session_1"):
    if event.visible:
        print(event.data, end="", flush=True)
```

### Event Helper Functions

```python
from safesquid.core.stream import (
    status_event,
    token_event,
    tool_call_event,
    tool_result_event,
    done_event,
)

# Create events easily
yield status_event("Thinking...", session_id)
yield token_event("Hello", session_id)
```

## Migration Guide

### From Non-Streaming AgentLoop

**Before:**
```python
from safesquid.agent.loop import AgentLoop

agent = AgentLoop(llm_provider, memory_manager, tool_executor)
response = await agent.run("Hello", "session_1")
print(response)  # Complete response at once
```

**After:**
```python
from safesquid.agent.loop_streaming import StreamingAgentLoop

agent = StreamingAgentLoop(llm_provider.chat_stream, memory_manager, tool_executor)
async for event in agent.run_stream("Hello", "session_1"):
    if event.visible and event.type == StreamEventType.TOKEN:
        print(event.data, end="", flush=True)  # Typewriter effect
```

## Best Practices

### 1. Handle Errors Gracefully

```python
async for event in agent.run_stream(input, session_id):
    if event.type == StreamEventType.ERROR:
        log_error(event.data)
        continue
    if event.visible:
        yield event
```

### 2. Filter Events for Different UIs

```python
# Mobile UI - minimal updates
if event.type in (StreamEventType.TOKEN, StreamEventType.DONE):
    send_to_mobile(event)

# Desktop UI - full details
if event.visible:
    send_to_desktop(event)
```

### 3. Buffer Tokens for Better Performance

```python
# Buffer small tokens for efficiency
buffer = []
async for event in stream:
    if event.type == StreamEventType.TOKEN:
        buffer.append(event.data)
        if len(buffer) >= 5:  # Every 5 tokens
            yield "".join(buffer)
            buffer = []
```

## Troubleshooting

### Issue: Tokens not streaming

**Solution:** Check that your LLM provider supports `chat_stream()`:
```python
assert hasattr(provider, 'chat_stream')
```

### Issue: Hidden events showing

**Solution:** Filter by `event.visible`:
```python
if not event.visible:
    continue
```

### Issue: Slow streaming

**Solution:** Reduce `token_buffer_size` in config:
```yaml
streaming:
  token_buffer_size: 1  # Real-time
```

## Performance Tips

1. **Use HTTP/2** for WebSocket and SSE connections
2. **Enable compression** for SSE responses
3. **Buffer tokens** on high-latency connections
4. **Disable emoji** in console for better performance

## Security Considerations

- **Thought hiding**: Prevents prompt injection exposure
- **Observation hiding**: Protects tool output details
- **Session isolation**: Each session has independent streaming

## Future Enhancements

- [ ] Incremental placeholder restoration during streaming
- [ ] Configurable event filters per channel
- [ ] Streaming progress for subagent tasks
- [ ] Multi-language status messages

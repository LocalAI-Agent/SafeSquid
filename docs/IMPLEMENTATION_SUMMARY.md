# Architecture Implementation Summary

## Overview

This document summarizes the architectural improvements implemented for SafeSquid's sanitization flow and placeholder management system.

## Implemented Components

### 1. ADR Documents (`docs/adr/`)

Created 5 Architecture Decision Records:

| ADR | Title | Description |
|-----|-------|-------------|
| ADR-001 | Hybrid Storage | Memory + SQLite persistence for placeholder mappings |
| ADR-002 | Placeholder Context | Unified context management for placeholders |
| ADR-003 | Tool Interceptor | Interceptor pattern for automatic placeholder restoration |
| ADR-004 | Channel Abstraction | Base class for communication channels |
| ADR-005 | Context Window | Token budget management for LLM prompts |

### 2. New Modules

#### `safesquid/processor/context.py`
- **PlaceholderContext**: Encapsulates placeholder mappings for a session
- **PlaceholderEntry**: Individual placeholder entry with metadata
- Features: Serialization, merging, expiration, statistics

#### `safesquid/processor/mapper.py` (Enhanced)
- **PlaceholderMapper**: Enhanced with context support
- **MapperConfig**: Configuration for persistence options
- Backward compatible with original API

#### `safesquid/processor/interceptor.py`
- **PlaceholderInterceptor**: Auto-restores placeholders before tool execution
- **InterceptorConfig**: Configuration for interception behavior
- **ToolExecutionPipeline**: Chain multiple interceptors

#### `safesquid/processor/restoration.py`
- **RestorationService**: Multi-level error recovery for restoration
- **RestorationResult**: Detailed restoration results
- Fallback levels: Normal → Partial → Best-effort → Raw

#### `safesquid/storage/`
- **StorageBackend**: Abstract base class for storage
- **SQLiteStorage**: SQLite implementation with TTL support
- Features: Async operations, encryption-ready, automatic cleanup

#### `safesquid/channels/`
- **Channel**: Abstract base class with template method pattern
- **Message**: Message dataclass
- **ConsoleChannel**: CLI implementation

#### `safesquid/context/`
- **ContextManager**: Token window management
- **TokenBudget**: Budget allocation per model
- **TokenCounter**: Token counting with tiktoken fallback

### 3. Updated Modules

#### `safesquid/processor/sanitizer.py`
- Enhanced `_detect_entities()` to use regex as complement to NER
- Now detects more entities in regex-only mode

#### `safesquid/processor/audit.py`
- Added `log_restoration()` async method
- Better audit trail for placeholder operations

#### `safesquid/processor/__init__.py`
- Export all new classes and services

### 4. Tests (`tests/test_sanitization_integration.py`)

30 comprehensive integration tests covering:
- PlaceholderContext operations (7 tests)
- Enhanced PlaceholderMapper (5 tests)
- SQLiteStorage backend (3 tests)
- PlaceholderInterceptor (3 tests)
- RestorationService (5 tests)
- Full sanitization flow integration (4 tests)
- ContextManager (3 tests)

**Test Results**: 30/30 passing ✅

## Usage Examples

### Basic Placeholder Management

```python
from safesquid.processor import PlaceholderMapper, PlaceholderContext

# Create mapper
mapper = PlaceholderMapper()

# Add mappings
mapper.add_mapping("session1", "[EMAIL:1]", "user@example.com", "EMAIL")

# Restore
text = "Send to [EMAIL:1]"
restored = mapper.restore_placeholders("session1", text)
# Result: "Send to user@example.com"

# Get context
ctx = mapper.get_context("session1")
stats = ctx.get_stats()
```

### With Persistence

```python
from safesquid.processor import PlaceholderMapper, MapperConfig
from safesquid.storage import SQLiteStorage

# Create storage
storage = SQLiteStorage("./data/mappings.db")

# Configure mapper with persistence
config = MapperConfig(
    persistence_enabled=True,
    storage_backend=storage,
)

mapper = PlaceholderMapper(config)
```

### Tool Interceptor

```python
from safesquid.processor import (
    PlaceholderMapper,
    PlaceholderInterceptor,
    ToolExecutor,
)

# Setup
mapper = PlaceholderMapper()
interceptor = PlaceholderInterceptor(mapper)
executor = ToolExecutor(interceptor=interceptor)

# Tool calls are automatically restored
tool_call = {
    "tool_name": "send_email",
    "arguments": {"to": "[EMAIL:1]"},
}

# Interceptor restores [EMAIL:1] before execution
result = await executor.execute(tool_call, session_id="s1")
```

### Restoration with Error Recovery

```python
from safesquid.processor import RestorationService

service = RestorationService(mapper)

# Automatic fallback through multiple levels
result = service.restore("session1", "Contact [EMAIL:1]")

if result.success:
    print(f"Restored: {result.text}")
else:
    print(f"Partial: {result.text}")
    print(f"Failed: {result.failed_placeholders}")
```

### Channel Implementation

```python
from safesquid.channels import ConsoleChannel
from safesquid.processor import Sanitizer, PlaceholderMapper
from safesquid.agent import AgentLoop

# Setup components
sanitizer = Sanitizer(mode="ner")
mapper = PlaceholderMapper()
agent = AgentLoop(...)

# Create channel
channel = ConsoleChannel(sanitizer, mapper, agent)

# Run
await channel.run_loop()
```

### Context Window Management

```python
from safesquid.context import ContextManager, TokenBudget

# Create manager for GPT-4
manager = ContextManager(model_name="gpt-4")

# Build prompt within budget
prompt = manager.build_prompt(
    messages=conversation_messages,
    context=long_term_context,
    system_prompt="You are a helpful assistant.",
)

# Check token usage
available = manager.get_available_tokens(messages)
```

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                      User Channel                           │
│  (Console/Telegram/WeChat/WebSocket)                        │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                   Sanitizer                                 │
│  - NER Model (dslim/bert-base-NER)                          │
│  - Regex Patterns (EMAIL, PHONE, ID)                        │
│  - Output: sanitized text + mappings                        │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│              PlaceholderMapper                              │
│  ┌─────────────────┐    ┌─────────────────┐                │
│  │ Memory Layer    │    │ SQLite (opt)    │                │
│  │ - PlaceholderCtx│◄──►│ - Persistence   │                │
│  │ - Fast access   │    │ - Crash recovery│                │
│  └─────────────────┘    └─────────────────┘                │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                   Agent Loop                                │
│  - LangGraph ReAct                                          │
│  - Sanitized input to LLM                                   │
│  - Tool call decisions                                      │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│            PlaceholderInterceptor                           │
│  - Auto-restore before tool execution                       │
│  - Validation                                               │
│  - Audit logging                                            │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                 Tool Executor                               │
│  - Built-in tools (sandbox)                                 │
│  - MCP services                                             │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────┐
│             RestorationService                              │
│  - Level 1: Normal restoration                              │
│  - Level 2: Partial restoration                             │
│  - Level 3: Best-effort restoration                         │
│  - Level 4: Raw fallback                                    │
└─────────────────────┬───────────────────────────────────────┘
                      │
                      ▼
                  User Response
              (original data restored)
```

## Testing

Run all tests:
```bash
pytest tests/test_sanitization_integration.py -v
pytest tests/test_processor.py -v
```

## Migration Guide

### For Existing Code

The enhanced `PlaceholderMapper` is backward compatible:

```python
# Old code still works
mapper = PlaceholderMapper()
mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
restored = mapper.restore_placeholders("s1", "Send to [EMAIL:1]")
```

### For New Features

Use the new context API:
```python
# Get context for advanced operations
ctx = mapper.get_context("s1")
exported = ctx.export()  # Serialize
stats = ctx.get_stats()  # Statistics
```

## Next Steps

1. **Documentation**: Update user-facing docs with new features
2. **Performance Testing**: Benchmark with large conversations
3. **Security Review**: Audit encryption implementation
4. **Channel Implementations**: Add Telegram, WeChat, WebSocket channels
5. **MCP Integration**: Complete MCP client for cloud services

## References

- ADR Documents: `docs/adr/`
- Integration Tests: `tests/test_sanitization_integration.py`
- Sanitization Flow: `docs/SANITIZATION_FLOW.md`

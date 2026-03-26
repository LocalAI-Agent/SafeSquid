# Sanitization Flow

This document describes the complete sanitization flow in SafeSquid, explaining how sensitive data is protected throughout the request/response lifecycle.

## Overview

SafeSquid implements a **local-first privacy protection** model. All sensitive information is identified and replaced with placeholders **before** being sent to cloud LLMs or external services.

```
┌─────────────────────────────────────────────────────────────────┐
│                    User Input (Raw)                             │
│  "Email john.doe@example.com about the meeting at 123 Main St"  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Local Safety Processor                             │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  1. NER Model Detection                                   │  │
│  │     - dslim/bert-base-NER (default)                       │  │
│  │     - Qwen2.5-1.5B (optional)                             │  │
│  │     - Qwen2.5-7B (optional)                               │  │
│  │                                                           │  │
│  │  2. Regex Fallback                                        │  │
│  │     - Email patterns                                      │  │
│  │     - Phone patterns                                      │  │
│  │     - ID card patterns                                    │  │
│  │                                                           │  │
│  │  3. Placeholder Replacement                               │  │
│  │     - john.doe@example.com → [EMAIL:1]                    │  │
│  │     - 123 Main St → [ADDRESS:1]                           │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Placeholder Mapping (Local Memory)                 │
│  {                                                              │
│    "[EMAIL:1]": {"value": "john.doe@example.com", ...},        │
│    "[ADDRESS:1]": {"value": "123 Main St", ...}                │
│  }                                                              │
│  - Session-isolated                                             │
│  - TTL-based expiration (default: 30 min)                       │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Sanitized Input (To Cloud LLM)                     │
│  "Email [EMAIL:1] about the meeting at [ADDRESS:1]"             │
│  ✓ No sensitive data leaves the device                          │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Cloud LLM Processing                               │
│  - ReAct reasoning loop                                         │
│  - Tool selection                                               │
│  - Response generation                                          │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│              Response Processing                                │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  1. Placeholder Restoration                               │  │
│  │     - [EMAIL:1] → john.doe@example.com                    │  │
│  │     - [ADDRESS:1] → 123 Main St                           │  │
│  │                                                           │  │
│  │  2. Secondary Sanitization (for MCP results)              │  │
│  │     - Detect new sensitive data in responses              │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Final Response                               │
│  "I'll email john.doe@example.com about the meeting..."         │
└─────────────────────────────────────────────────────────────────┘
```

## Component Details

### 1. Sanitizer (`processor/sanitizer.py`)

The `Sanitizer` class is responsible for detecting and replacing sensitive information.

**Supported Entity Types:**
| Type | Placeholder | Example |
|------|-------------|---------|
| Email | `[EMAIL:1]` | `user@example.com` |
| Phone | `[PHONE:1]` | `13800138000` |
| Person Name | `[PERSON:1]` | `John Smith` |
| Location/Address | `[ADDRESS:1]` | `123 Main St` |
| ID Number | `[ID:1]` | `110101199001011234` |
| Bank Account | `[BANK:1]` | Account numbers |
| Password | `[PASSWORD:1]` | Passwords |

**Sanitization Modes:**

| Mode | Model | Memory | Latency | Best For |
|------|-------|--------|---------|----------|
| `ner` | dslim/bert-base-NER | <500MB | <100ms | Low-end devices |
| `qwen1.5b` | Qwen2.5-1.5B | 1-2GB | <300ms | Most users |
| `qwen7b` | Qwen2.5-7B | 4-8GB | <500ms | High accuracy needs |

**Usage:**
```python
from safesquid.processor import Sanitizer

sanitizer = Sanitizer(mode="ner")

text = "Contact john@example.com or call 13800138000"
sanitized, mapping = sanitizer.sanitize(text)

print(sanitized)  # "Contact [EMAIL:1] or call [PHONE:1]"
print(mapping)    # {"[EMAIL:1]": {"value": "john@example.com", ...}}
```

### 2. Placeholder Mapper (`processor/mapper.py`)

The `PlaceholderMapper` manages the mapping between placeholders and original values.

**Key Features:**
- **Session Isolation**: Each session has its own mapping context
- **TTL-based Expiration**: Mappings expire after 30 minutes by default
- **Thread-safe**: Safe for concurrent access
- **Optional Persistence**: Can persist to Redis/SQLite

**Usage:**
```python
from safesquid.processor import PlaceholderMapper

mapper = PlaceholderMapper()

# Add mappings
mapper.add_mapping(
    session_id="session_123",
    placeholder="[EMAIL:1]",
    value="john@example.com",
    category="EMAIL",
)

# Restore placeholders
text = "Email [EMAIL:1] now"
restored = mapper.restore_placeholders("session_123", text)
# "Email john@example.com now"
```

### 3. Restoration Service (`processor/restoration.py`)

The `PlaceholderRestorer` handles restoring placeholders before calling external services.

**Use Case:** When calling an MCP service (e.g., email API), placeholders must be restored so the service can use the actual values.

**Usage:**
```python
from safesquid.processor import PlaceholderRestorer, PlaceholderMapper

mapper = PlaceholderMapper()
restorer = PlaceholderRestorer(mapper)

# Add mapping
mapper.add_mapping("sess1", "[EMAIL:1]", "john@example.com", "EMAIL")

# Restore before calling external service
result = restorer.restore("sess1", "Send to [EMAIL:1]")
print(result.text)  # "Send to john@example.com"
```

### 4. Interceptor (`processor/interceptor.py`)

The `ServiceInterceptor` and `MCPInterceptor` handle data flowing to/from external services.

**Outbound Flow (to MCP service):**
1. Detect placeholders in request
2. Restore to real values
3. Log restoration for audit
4. Send to external service

**Inbound Flow (from MCP service):**
1. Receive response
2. Secondary sanitization (detect new sensitive data)
3. Return sanitized result

**Usage:**
```python
from safesquid.processor import (
    Sanitizer, PlaceholderMapper, PlaceholderRestorer,
    MCPInterceptor
)

sanitizer = Sanitizer()
mapper = PlaceholderMapper()
restorer = PlaceholderRestorer(mapper)

interceptor = MCPInterceptor(sanitizer, restorer)

# Before calling MCP tool
ctx = interceptor.intercept_outbound(
    session_id="sess1",
    data={"to": "[EMAIL:1]", "body": "Hello"},
    service_name="email",
)
# ctx.processed_data = {"to": "john@example.com", "body": "Hello"}

# After receiving MCP result
ctx = interceptor.intercept_inbound(
    session_id="sess1",
    data="Sent to john@example.com at 123 Main St",
    service_name="email",
)
# ctx.processed_data = "Sent to [EMAIL:1] at [ADDRESS:1]"
```

## Security Considerations

### Trust Boundary

```
┌─────────────────────────────────────────┐
│     Trusted Zone (Local Device)         │
│  ┌───────────┐  ┌───────────┐          │
│  │ Sanitizer │  │  Mapper   │          │
│  │           │  │ Restorer  │          │
│  └───────────┘  └───────────┘          │
│                                         │
│  ═══════════════════════════════════    │
│           Trust Boundary                │
│  ═══════════════════════════════════    │
│                                         │
│  ┌───────────┐  ┌───────────┐          │
│  │ Cloud LLM │  │   MCP     │          │
│  │           │  │  Services │          │
│  └───────────┘  └───────────┘          │
└─────────────────────────────────────────┘
```

### Attack Mitigations

| Attack | Mitigation |
|--------|------------|
| **Prompt Injection** | Secondary sanitization of all external outputs |
| **Placeholder Collision** | Session-level isolation prevents cross-session leakage |
| **Data Leakage** | All sensitive data replaced before leaving device |
| **MCP Service Hijacking** | TLS + response validation + circuit breaker |

## Audit Logging

All sanitization and restoration operations are logged for compliance:

```python
from safesquid.processor import AuditLogger

audit = AuditLogger("./data/audit.db")

# Log sanitization
audit.log(
    operation="sanitize",
    session_id="sess1",
    details={"entities_found": 2, "types": ["EMAIL", "ADDRESS"]},
    result="success",
)

# Log restoration
audit.log(
    operation="restoration",
    session_id="sess1",
    details={"placeholders_restored": ["[EMAIL:1]"]},
    result="success",
)

# Query audit logs
logs = audit.query(session_id="sess1")
```

## Configuration

Configure sanitization in `config.yaml`:

```yaml
# Local Safety Processor
local_processor:
  # Sanitization mode: ner | qwen1.5b | qwen7b
  model: "ner"
  sandbox: true

# Placeholder Mapper
mapper:
  default_ttl: 1800  # 30 minutes
  persistence_enabled: false

# Audit Log
audit:
  enabled: true
  path: "./data/audit.db"
```

## Best Practices

1. **Always sanitize before sending to cloud**: Use the channel pipeline which handles this automatically.

2. **Use session isolation**: Each user session should have its own placeholder mappings.

3. **Set appropriate TTL**: Balance between convenience and security. Shorter TTL = less risk.

4. **Enable audit logging**: Essential for compliance and debugging.

5. **Secondary sanitization**: Always sanitize responses from external services.

6. **Monitor placeholder usage**: High placeholder counts may indicate issues.

## Troubleshooting

### Placeholders not restoring

**Symptoms:** Response contains `[EMAIL:1]` instead of actual email.

**Causes:**
- Session ID mismatch
- Mapping expired (TTL)
- Mapper not properly initialized

**Solution:**
```python
# Check session ID consistency
print(f"Session: {session_id}")
print(f"Mapper stats: {mapper.get_stats()}")

# Check if mapping exists
value = mapper.get_value(session_id, "[EMAIL:1]")
print(f"Mapping exists: {value is not None}")
```

### NER model not detecting entities

**Symptoms:** Sensitive data not being replaced.

**Causes:**
- Model not loaded (transformers not installed)
- Wrong mode selected
- Entity type not supported

**Solution:**
```python
# Check model loading
sanitizer = Sanitizer(mode="ner")
print(f"Model loaded: {sanitizer._model is not None}")

# Try regex-only detection
entities = sanitizer._regex_detect(text)
print(f"Regex entities: {entities}")

# Consider using qwen1.5b for better accuracy
sanitizer = Sanitizer(mode="qwen1.5b")
```

## Performance Optimization

1. **Use NER mode for high-throughput**: Faster than LLM modes.

2. **Batch sanitization**: Sanitize multiple inputs together when possible.

3. **Cache frequent mappings**: For repeated values, cache the placeholder.

4. **Adjust TTL**: Shorter TTL means less memory usage.

## Future Enhancements

- [ ] Custom entity type definitions
- [ ] User-defined sanitization rules
- [ ] Differential privacy for analytics
- [ ] Encrypted placeholder storage
- [ ] Multi-language NER support

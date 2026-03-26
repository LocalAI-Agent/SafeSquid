# ADR-001: Hybrid Storage for Placeholder Mappings

## Status
Accepted

## Context

The current `PlaceholderMapper` stores all placeholder mappings in memory only. This creates several risks:

1. **Data Loss on Crash**: If the application crashes or restarts, all placeholder mappings are lost
2. **Multi-turn Conversation Break**: Long conversations may lose context if the process restarts
3. **Single Process Limitation**: In-memory storage prevents multi-instance deployments

### Current Implementation
```python
class PlaceholderMapper:
    def __init__(self):
        self._mappings: Dict[str, Dict[str, PlaceholderEntry]] = {}
        # Pure in-memory storage
```

## Decision

Implement a **hybrid storage strategy** with:
- **Memory layer**: Fast access for active mappings
- **Persistence layer** (optional): SQLite with encryption for crash recovery

### Architecture
```
┌─────────────────────────────────────────┐
│         PlaceholderMapper               │
│  ┌─────────────┐    ┌─────────────────┐ │
│  │ Memory Layer│    │ Persistence     │ │
│  │ - Active    │◄──►│ - SQLite (AES)  │ │
│  │ - Fast O(1) │    │ - Crash Recovery│ │
│  └─────────────┘    └─────────────────┘ │
└─────────────────────────────────────────┘
```

### Configuration
```yaml
session:
  placeholder_ttl: 1800
  persistence:
    enabled: true
    encryption_key: ${PLACEHOLDER_DB_KEY}
    path: "./data/mappings.db"
```

## Consequences

### Positive
- ✅ Crash recovery - mappings survive restarts
- ✅ Multi-instance support - shared persistence layer
- ✅ Configurable - can disable for simple deployments
- ✅ Backward compatible - memory-only mode still works

### Negative
- ⚠️ Increased complexity in implementation
- ⚠️ Need to handle encryption key management
- ⚠️ Slight performance overhead for persistence
- ⚠️ Additional dependency (cryptography for encryption)

### Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Encryption key leakage | Store in environment variable, never in config file |
| Database corruption | WAL mode + periodic backups |
| Performance degradation | Async writes, batch operations |

## Implementation Notes

1. Use `aiosqlite` for async database operations
2. Encrypt sensitive values with AES-256-GCM
3. Implement write-behind caching for performance
4. Add migration path for existing deployments

## References
- [SQLite Encryption Extension](https://www.sqlite.org/encrypt.html)
- [Python cryptography library](https://cryptography.io/)

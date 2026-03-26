# ADR-002: Unified Placeholder Context Management

## Status
Accepted

## Context

Currently, placeholder mappings are stored directly in `PlaceholderMapper` without a structured context object. This leads to:

1. **Scattered State**: Mapping state is distributed across method calls
2. **No Conversation Tracking**: Cannot track which turn a placeholder was created
3. **Difficult Merging**: Combining mappings from multiple sources is error-prone
4. **No Export/Import**: Cannot serialize context for persistence or debugging

### Current Usage Pattern
```python
# Mappings stored directly in mapper
mapper.add_mapping(session_id, placeholder, value, category)

# No way to get all mappings as a unit
# No conversation turn tracking
# No serialization support
```

## Decision

Create a `PlaceholderContext` class that encapsulates:
- Session identification
- Conversation turn tracking
- Mapping dictionary
- Timestamps (created, expires)
- Serialization methods

### Class Design
```python
@dataclass
class PlaceholderContext:
    session_id: str
    conversation_turn: int
    mappings: Dict[str, PlaceholderEntry]
    created_at: float
    expires_at: float
    metadata: Dict[str, Any]
    
    def add_mapping(self, placeholder: str, value: Any, category: str) -> None
    def restore(self, text: str) -> str
    def merge(self, other: 'PlaceholderContext') -> 'PlaceholderContext'
    def export(self) -> bytes  # For persistence
    def is_expired(self) -> bool
    def clone(self) -> 'PlaceholderContext'
```

### Integration with AgentLoop
```python
class AgentLoop:
    async def run(self, user_input: str, session_id: str) -> str:
        # Get or create context
        ctx = self.placeholder_store.get_or_create(session_id)
        
        # Sanitize and update context
        sanitized, new_mappings = self.sanitizer.sanitize(user_input)
        for ph, info in new_mappings.items():
            ctx.add_mapping(ph, info['value'], info['category'])
        
        # Execute agent
        response = await self._graph.ainvoke(...)
        
        # Restore using context
        return ctx.restore(response)
```

## Consequences

### Positive
- ✅ Encapsulated state - all mapping logic in one place
- ✅ Conversation tracking - know when placeholders were created
- ✅ Serializable - can persist/export contexts
- ✅ Merge support - combine contexts safely
- ✅ Better testing - context can be tested in isolation

### Negative
- ⚠️ Breaking change - requires updating existing code
- ⚠️ More objects in memory - each session has a context object
- ⚠️ Migration needed - existing `PlaceholderMapper` API changes

### Migration Path

1. Keep `PlaceholderMapper` as facade
2. Internally use `PlaceholderContext`
3. Deprecate old methods gradually
4. Provide compatibility layer

## Implementation Notes

```python
# Export format (for persistence)
{
    "version": 1,
    "session_id": "abc123",
    "conversation_turn": 5,
    "created_at": 1234567890.0,
    "expires_at": 1234569690.0,
    "mappings": {
        "[EMAIL:1]": {
            "value": "<encrypted>",
            "category": "EMAIL",
            "created_at": 1234567890.0
        }
    },
    "metadata": {"user_agent": "SafeSquid/0.1.0"}
}
```

## References
- Domain-Driven Design: Aggregate Roots
- Dataclass documentation: https://docs.python.org/3/library/dataclasses.html

# ADR-003: Interceptor Pattern for Tool Execution

## Status
Accepted

## Context

Currently, placeholder restoration before tool execution is handled ad-hoc in the calling code. This creates several issues:

1. **Scattered Logic**: Each tool caller must remember to restore placeholders
2. **Error-Prone**: Easy to forget restoration, leading to tools receiving `[EMAIL:1]` instead of real values
3. **No Central Control**: Cannot add cross-cutting concerns (logging, validation) easily
4. **Testing Difficulty**: Must test restoration logic in every tool caller

### Current Pattern
```python
# In agent loop or tool caller
tool_call = get_tool_call_from_llm()

# Manual restoration (easy to forget!)
restored_args = {}
for key, value in tool_call["arguments"].items():
    if isinstance(value, str):
        restored_args[key] = mapper.restore_placeholders(session_id, value)
    else:
        restored_args[key] = value

result = await executor.execute(tool_call["tool_name"], **restored_args)
```

## Decision

Implement an **Interceptor Pattern** that:
1. Intercepts tool calls before execution
2. Automatically restores placeholders
3. Can add cross-cutting concerns (logging, validation, rate limiting)

### Design
```
┌─────────────────────────────────────────────────┐
│              ToolExecutor                        │
│  ┌─────────────────────────────────────────┐   │
│  │  PlaceholderInterceptor                  │   │
│  │  - intercept(tool_call, session_id)      │   │
│  │  - restore_placeholders(arguments)       │   │
│  │  - validate_restoration(completeness)    │   │
│  └─────────────────────────────────────────┘   │
│                    │                            │
│                    ▼                            │
│  ┌─────────────────────────────────────────┐   │
│  │  Actual Tool Implementation              │   │
│  └─────────────────────────────────────────┘   │
└─────────────────────────────────────────────────┘
```

### API Design
```python
class PlaceholderInterceptor:
    def __init__(self, mapper: PlaceholderMapper, logger: AuditLogger = None):
        self.mapper = mapper
        self.logger = logger
    
    async def intercept(self, tool_call: dict, session_id: str) -> dict:
        """
        Intercept tool call and restore placeholders.
        
        Returns:
            Modified tool_call with restored arguments
        """
        restored_args = {}
        for key, value in tool_call.get("arguments", {}).items():
            if isinstance(value, str):
                original = value
                restored = self.mapper.restore_placeholders(session_id, value)
                
                # Log if restoration occurred
                if self.logger and original != restored:
                    await self.logger.log_restoration(
                        session_id=session_id,
                        placeholder=original,
                        tool=tool_call["tool_name"]
                    )
                
                restored_args[key] = restored
            else:
                restored_args[key] = value
        
        return {
            "tool_name": tool_call["tool_name"],
            "arguments": restored_args,
        }

# Integration
class ToolExecutor:
    def __init__(self, interceptor: Optional[PlaceholderInterceptor] = None):
        self.interceptor = interceptor
    
    async def execute(self, tool_call: dict, session_id: str) -> ToolResult:
        # Apply interceptor if present
        if self.interceptor:
            tool_call = await self.interceptor.intercept(tool_call, session_id)
        
        return await self._execute_tool(tool_call)
```

## Consequences

### Positive
- ✅ Automatic restoration - no manual code needed
- ✅ Single responsibility - restoration logic in one place
- ✅ Extensible - can add validation, logging, rate limiting
- ✅ Testable - interceptor can be tested independently
- ✅ Optional - can disable for tools that don't need restoration

### Negative
- ⚠️ Additional layer - slight complexity increase
- ⚠️ Performance overhead - one more async call
- ⚠️ Debugging - stack traces include interceptor

### Extension Points

Future interceptors that can be chained:
```python
class ToolExecutionPipeline:
    def __init__(self):
        self.interceptors = [
            PlaceholderInterceptor(mapper),
            ValidationInterceptor(schema_validator),
            RateLimitInterceptor(limiter),
            LoggingInterceptor(audit_logger),
        ]
    
    async def execute(self, tool_call, session_id):
        for interceptor in self.interceptors:
            tool_call = await interceptor.intercept(tool_call, session_id)
        return await self._execute_tool(tool_call)
```

## Implementation Notes

1. Use `Optional[PlaceholderInterceptor]` for backward compatibility
2. Support interceptor chaining for future extensibility
3. Add metrics for restoration success/failure rates
4. Consider async vs sync interceptors

## References
- Interceptor Pattern: https://en.wikipedia.org/wiki/Interceptor_pattern
- Chain of Responsibility: https://refactoring.guru/design-patterns/chain-of-responsibility

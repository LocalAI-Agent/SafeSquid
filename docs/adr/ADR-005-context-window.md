# ADR-005: Context Window Management

## Status
Accepted

## Context

As conversations grow longer, the prompt sent to the LLM can exceed token limits. Without proper management, this leads to:
1. **API Errors**: Requests fail when exceeding model's context window
2. **Lost Context**: Naive truncation may remove important information
3. **Inconsistent Behavior**: Different models have different token limits

### Current State
The current `AgentLoop._build_prompt()` concatenates:
- System prompt
- Context from memory
- All conversation messages

No token limit checking or intelligent truncation exists.

## Decision

Implement a **ContextManager** that:
1. Tracks token count
2. Applies intelligent truncation strategies
3. Prioritizes recent messages
4. Supports compression for older messages

### Design
```
┌─────────────────────────────────────────────┐
│            ContextManager                   │
│                                             │
│  + build_prompt(messages, context) -> str   │
│  + count_tokens(text) -> int                │
│  + truncate(messages, max_tokens) -> list   │
│                                             │
│  Strategies:                                │
│  - Recent-first retention                   │
│  - Summary compression for old messages     │
│  - Tool call detail removal                 │
│  - System prompt optimization               │
└─────────────────────────────────────────────┘
```

### Token Budget Allocation
```
┌─────────────────────────────────────────┐
│ Total Context Window (e.g., 8000 tokens)│
├─────────────────────────────────────────┤
│ System Prompt (500 tokens) - Fixed      │
├─────────────────────────────────────────┤
│ Long-term Context (1500 tokens) - Optional│
├─────────────────────────────────────────┤
│ Recent Messages (4000 tokens) - Priority│
├─────────────────────────────────────────┤
│ Current Input (500 tokens) - Required   │
├─────────────────────────────────────────┤
│ Response Buffer (1500 tokens) - Reserve │
└─────────────────────────────────────────┘
```

### Implementation
```python
@dataclass
class TokenBudget:
    total: int
    system: int
    context: int
    recent_messages: int
    current_input: int
    response_buffer: int
    
    @classmethod
    def for_model(cls, model_name: str) -> 'TokenBudget':
        """Create budget based on model's context window."""
        budgets = {
            "gpt-4o": cls(total=128000, system=500, context=2000, 
                         recent_messages=10000, current_input=500, 
                         response_buffer=4000),
            "gpt-4-turbo": cls(total=128000, system=500, context=2000,
                               recent_messages=10000, current_input=500,
                               response_buffer=4000),
            "gpt-3.5-turbo": cls(total=16385, system=500, context=1000,
                                 recent_messages=4000, current_input=500,
                                 response_buffer=2000),
            "default": cls(total=8000, system=500, context=1500,
                          recent_messages=4000, current_input=500,
                          response_buffer=1500),
        }
        return budgets.get(model_name, budgets["default"])


class ContextManager:
    def __init__(self, budget: TokenBudget, summarizer: Optional[Callable] = None):
        self.budget = budget
        self.summarizer = summarizer  # Optional: LLM-based summarizer
    
    def build_prompt(
        self,
        messages: List[Message],
        context: str = "",
        system_prompt: str = "",
    ) -> str:
        """Build prompt within token budget."""
        
        # 1. Start with system prompt (fixed)
        prompt_parts = [system_prompt]
        used_tokens = self.count_tokens(system_prompt)
        
        # 2. Add context if fits
        if context and used_tokens + self.count_tokens(context) <= self.budget.context:
            prompt_parts.append(context)
            used_tokens += self.count_tokens(context)
        
        # 3. Add messages (most recent first, within budget)
        remaining_for_messages = (
            self.budget.recent_messages 
            - (used_tokens - self.count_tokens(system_prompt))
        )
        truncated_messages = self._truncate_messages(
            messages, 
            remaining_for_messages
        )
        for msg in truncated_messages:
            prompt_parts.append(f"{msg.role}: {msg.content}")
        
        return "\n\n".join(prompt_parts)
    
    def _truncate_messages(
        self, 
        messages: List[Message], 
        max_tokens: int
    ) -> List[Message]:
        """Truncate messages to fit within token budget."""
        if not messages:
            return []
        
        # Strategy 1: Keep most recent messages
        result = []
        used_tokens = 0
        
        # Process from newest to oldest
        for msg in reversed(messages):
            msg_tokens = self.count_tokens(msg.content)
            if used_tokens + msg_tokens <= max_tokens:
                result.insert(0, msg)
                used_tokens += msg_tokens
            else:
                # Try to compress older messages
                if self.summarizer and len(result) < 3:
                    summary = self.summarizer(msg.content)
                    compressed_msg = Message(
                        role=msg.role,
                        content=f"[Summary: {summary}]"
                    )
                    result.insert(0, compressed_msg)
                break
        
        return result
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        # Use tiktoken for OpenAI models
        try:
            import tiktoken
            encoder = tiktoken.get_encoding("cl100k_base")
            return len(encoder.encode(text))
        except ImportError:
            # Fallback: rough estimate (4 chars per token)
            return len(text) // 4
```

### Integration with AgentLoop
```python
class AgentLoop:
    def __init__(self, ..., context_manager: Optional[ContextManager] = None):
        self.context_manager = context_manager or ContextManager(
            budget=TokenBudget.for_model(model_name)
        )
    
    def _build_prompt(self, state: AgentState) -> str:
        """Build prompt with token management."""
        # Get context from memory
        context = ""
        if self.memory_manager:
            session_id = state.context.get("session_id")
            context = self.memory_manager.get_context(session_id)
        
        # Build messages list
        messages = [Message(role=m["role"], content=m["content"]) 
                   for m in state.messages]
        
        # Use context manager to build prompt
        return self.context_manager.build_prompt(
            messages=messages,
            context=context,
            system_prompt=self._get_system_prompt(),
        )
```

## Consequences

### Positive
- ✅ Prevents token limit errors
- ✅ Intelligent truncation preserves important context
- ✅ Configurable per model
- ✅ Optional summarization for better compression
- ✅ Predictable behavior

### Negative
- ⚠️ Additional complexity
- ⚠️ Token counting has performance cost
- ⚠️ May lose context in very long conversations
- ⚠️ Summarization requires additional LLM calls

### Future Enhancements
1. **Vector-based importance scoring**: Keep important messages regardless of age
2. **Sliding window with overlap**: Smooth transitions between conversation segments
3. **User-configurable retention**: Let users mark important messages

## References
- OpenAI Tokenizer: https://platform.openai.com/tokenizer
- tiktoken library: https://github.com/openai/tiktoken
- LangChain memory types: https://python.langchain.com/docs/modules/memory/

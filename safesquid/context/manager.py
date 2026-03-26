"""
Context Manager for Token Window Management

Manages LLM context window with intelligent truncation strategies.
"""

import asyncio
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass, field


@dataclass
class TokenBudget:
    """
    Token budget allocation for different parts of the prompt.
    
    Attributes:
        total: Total context window size
        system: Reserved for system prompt
        context: Reserved for long-term context
        recent_messages: Reserved for recent conversation messages
        current_input: Reserved for current user input
        response_buffer: Reserved for model response
    """
    total: int = 8000
    system: int = 500
    context: int = 1500
    recent_messages: int = 4000
    current_input: int = 500
    response_buffer: int = 1500
    
    @classmethod
    def for_model(cls, model_name: str) -> 'TokenBudget':
        """
        Create budget based on model's context window.
        
        Args:
            model_name: Name of the model
            
        Returns:
            TokenBudget instance
        """
        budgets = {
            # GPT-4 family
            "gpt-4o": cls(
                total=128000, system=500, context=2000,
                recent_messages=10000, current_input=500, response_buffer=4000
            ),
            "gpt-4-turbo": cls(
                total=128000, system=500, context=2000,
                recent_messages=10000, current_input=500, response_buffer=4000
            ),
            "gpt-4": cls(
                total=8192, system=500, context=1000,
                recent_messages=3000, current_input=500, response_buffer=2000
            ),
            "gpt-4-32k": cls(
                total=32768, system=500, context=2000,
                recent_messages=8000, current_input=500, response_buffer=4000
            ),
            # GPT-3.5
            "gpt-3.5-turbo": cls(
                total=16385, system=500, context=1000,
                recent_messages=4000, current_input=500, response_buffer=2000
            ),
            # Claude
            "claude-3-opus": cls(
                total=200000, system=500, context=3000,
                recent_messages=20000, current_input=500, response_buffer=8000
            ),
            "claude-3-sonnet": cls(
                total=200000, system=500, context=3000,
                recent_messages=20000, current_input=500, response_buffer=8000
            ),
            # Ollama local models
            "llama2": cls(
                total=4096, system=300, context=500,
                recent_messages=2000, current_input=300, response_buffer=1000
            ),
            "llama3": cls(
                total=8192, system=500, context=1000,
                recent_messages=4000, current_input=500, response_buffer=2000
            ),
            "qwen2.5": cls(
                total=32768, system=500, context=2000,
                recent_messages=8000, current_input=500, response_buffer=4000
            ),
        }
        
        # Try exact match first, then prefix match
        if model_name in budgets:
            return budgets[model_name]
        
        # Try prefix match
        for name, budget in budgets.items():
            if model_name.lower().startswith(name):
                return budget
        
        # Default
        return cls()
    
    def available_for_messages(self) -> int:
        """Get tokens available for messages."""
        return self.recent_messages
    
    def validate(self, used_tokens: int) -> bool:
        """Check if usage is within budget."""
        return used_tokens <= self.total


@dataclass
class Message:
    """A conversation message."""
    role: str
    content: str
    timestamp: float = field(default_factory=lambda: asyncio.get_event_loop().time())
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def token_count(self, counter: 'TokenCounter') -> int:
        """Count tokens in this message."""
        return counter.count(self.content) + counter.count(self.role)


class TokenCounter:
    """
    Token counter for various models.
    
    Uses tiktoken for OpenAI models, fallback to estimation for others.
    """
    
    def __init__(self, model_name: str = "gpt-4"):
        """
        Initialize token counter.
        
        Args:
            model_name: Model name for encoding
        """
        self.model_name = model_name
        self._encoder = None
        self._init_encoder()
    
    def _init_encoder(self):
        """Initialize the tokenizer."""
        try:
            import tiktoken
            # Try to get encoding for OpenAI models
            try:
                self._encoder = tiktoken.encoding_for_model(self.model_name)
            except KeyError:
                # Fallback to cl100k_base for newer models
                self._encoder = tiktoken.get_encoding("cl100k_base")
        except ImportError:
            # tiktoken not available, use estimation
            self._encoder = None
    
    def count(self, text: str) -> int:
        """
        Count tokens in text.
        
        Args:
            text: Text to count
            
        Returns:
            Approximate token count
        """
        if self._encoder:
            return len(self._encoder.encode(text))
        else:
            # Fallback: ~4 characters per token for English
            # ~2 characters per token for Chinese
            has_chinese = any('\u4e00' <= c <= '\u9fff' for c in text)
            if has_chinese:
                return len(text) // 2
            else:
                return len(text) // 4
    
    def count_messages(self, messages: List[Message]) -> int:
        """
        Count tokens in a list of messages.
        
        Args:
            messages: List of messages
            
        Returns:
            Total token count
        """
        total = 0
        for msg in messages:
            total += self.count(msg.content)
            total += self.count(msg.role)
            total += 4  # Overhead per message
        return total


class ContextManager:
    """
    Manages LLM context window with intelligent truncation.
    
    Features:
    - Token budget allocation
    - Intelligent message truncation
    - Optional summarization for old messages
    - Model-aware token counting
    """
    
    def __init__(
        self,
        budget: Optional[TokenBudget] = None,
        model_name: str = "gpt-4",
        summarizer: Optional[Callable[[str], str]] = None,
    ):
        """
        Initialize context manager.
        
        Args:
            budget: Token budget (auto-created from model if not provided)
            model_name: Model name for token counting
            summarizer: Optional function to summarize old messages
        """
        self.budget = budget or TokenBudget.for_model(model_name)
        self.counter = TokenCounter(model_name)
        self.summarizer = summarizer
    
    def build_prompt(
        self,
        messages: List[Dict[str, str]],
        context: str = "",
        system_prompt: str = "",
    ) -> str:
        """
        Build prompt within token budget.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            context: Optional long-term context
            system_prompt: System prompt
            
        Returns:
            Formatted prompt string
        """
        prompt_parts = []
        
        # 1. System prompt (fixed)
        if system_prompt:
            prompt_parts.append(system_prompt)
        
        # 2. Context (if fits)
        if context:
            context_tokens = self.counter.count(context)
            if context_tokens <= self.budget.context:
                prompt_parts.append(f"Context:\n{context}")
        
        # 3. Messages (truncated if needed)
        available_for_messages = self.budget.available_for_messages()
        truncated_messages = self._truncate_messages(messages, available_for_messages)
        
        for msg in truncated_messages:
            prompt_parts.append(f"{msg['role']}: {msg['content']}")
        
        return "\n\n".join(prompt_parts)
    
    def _truncate_messages(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
    ) -> List[Dict[str, str]]:
        """
        Truncate messages to fit within token budget.
        
        Strategy:
        1. Keep most recent messages
        2. Compress older messages with summarization if available
        3. Remove tool call details first
        
        Args:
            messages: List of messages
            max_tokens: Maximum tokens for messages
            
        Returns:
            Truncated list of messages
        """
        if not messages:
            return []
        
        # Count tokens in all messages
        total_tokens = self.counter.count_messages([
            Message(role=m["role"], content=m["content"]) 
            for m in messages
        ])
        
        # If within budget, return all
        if total_tokens <= max_tokens:
            return messages
        
        # Strategy 1: Keep most recent messages
        result = []
        used_tokens = 0
        
        # Process from newest to oldest
        for msg in reversed(messages):
            msg_tokens = self.counter.count(msg["content"]) + 4  # overhead
            
            if used_tokens + msg_tokens <= max_tokens:
                result.insert(0, msg)
                used_tokens += msg_tokens
            else:
                # Try to compress with summarization
                if self.summarizer and len(result) < 3:
                    summary = self.summarizer(msg["content"])
                    compressed_msg = {
                        "role": msg["role"],
                        "content": f"[Summary: {summary}]",
                    }
                    compressed_tokens = self.counter.count(compressed_msg["content"]) + 4
                    
                    if used_tokens + compressed_tokens <= max_tokens:
                        result.insert(0, compressed_msg)
                        used_tokens += compressed_tokens
                break
        
        return result
    
    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        return self.counter.count(text)
    
    def get_available_tokens(
        self,
        messages: List[Dict[str, str]],
        context: str = "",
        system_prompt: str = "",
    ) -> int:
        """
        Calculate available tokens for response.
        
        Args:
            messages: Current messages
            context: Context string
            system_prompt: System prompt
            
        Returns:
            Available tokens for response
        """
        used = 0
        used += self.counter.count(system_prompt)
        used += self.counter.count(context)
        used += self.counter.count_messages([
            Message(role=m["role"], content=m["content"])
            for m in messages
        ])
        
        return self.budget.total - used
    
    def is_within_budget(
        self,
        messages: List[Dict[str, str]],
        context: str = "",
        system_prompt: str = "",
    ) -> bool:
        """Check if current content is within budget."""
        available = self.get_available_tokens(
            messages, context, system_prompt
        )
        return available >= self.budget.response_buffer

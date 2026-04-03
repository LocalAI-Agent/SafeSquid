# ADR-004: Channel Abstraction Layer

## Status
Accepted

## Context

SafeSquid needs to support multiple communication channels (Telegram, WeChat, Console, WebSocket, etc.). Currently, there is only an interface definition without a proper base class implementation.

### Problems
1. **Duplicated Logic**: Each channel would implement sanitization/restoration independently
2. **Inconsistent Behavior**: Different channels may handle edge cases differently
3. **Testing Overhead**: Must test sanitization flow for each channel separately
4. **Hard to Extend**: Adding new channels requires reimplementing common logic

## Decision

Create a **Channel Abstraction Layer** with:
1. **Abstract Base Class**: Defines the channel contract
2. **Template Method Pattern**: Standard processing pipeline
3. **Concrete Implementations**: Console, Telegram, WebSocket, etc.

### Architecture
```
┌─────────────────────────────────────────┐
│            Channel (Abstract)           │
│                                         │
│  + process(message) -> response         │  ← Template Method
│  + receive() -> Message                 │  ← Abstract
│  + send(response)                       │  ← Abstract
│  + get_session_id() -> str              │  ← Abstract/Hook
│                                         │
│  - sanitizer: Sanitizer                 │
│  - mapper: PlaceholderMapper            │
│  - agent: AgentLoop                     │
└─────────────────────────────────────────┘
                  ▲
                  │
    ┌─────────────┼─────────────┬─────────────┐
    │             │             │             │
┌───┴───┐   ┌─────┴─────┐ ┌────┴────┐ ┌─────┴─────┐
│Console│   │ Telegram  │ │ WeChat  │ │ WebSocket │
│Channel│   │ Channel   │ │ Channel │ │ Channel   │
└───────┘   └───────────┘ └─────────┘ └───────────┘
```

### Base Class Implementation
```python
class Channel(ABC):
    """Base class for all communication channels."""
    
    def __init__(
        self,
        sanitizer: Sanitizer,
        mapper: PlaceholderMapper,
        agent: AgentLoop,
        session_id: Optional[str] = None,
    ):
        self.sanitizer = sanitizer
        self.mapper = mapper
        self.agent = agent
        self._session_id = session_id
    
    async def process(self, raw_message: str) -> str:
        """
        Standard processing pipeline (Template Method).
        
        Flow:
        1. Sanitize input
        2. Store mappings
        3. Run agent
        4. Restore response
        5. Return to user
        """
        # Step 1: Sanitize
        sanitized_text, mappings = self.sanitizer.sanitize(raw_message)
        
        # Step 2: Store mappings
        session_id = self.get_session_id()
        for placeholder, info in mappings.items():
            self.mapper.add_mapping(
                session_id=session_id,
                placeholder=placeholder,
                value=info["value"],
                category=info["category"],
            )
        
        # Step 3: Run agent
        response = await self.agent.run(
            user_input=sanitized_text,
            session_id=session_id,
        )
        
        # Step 4: Restore
        final_response = self.mapper.restore_placeholders(
            session_id=session_id,
            text=response,
        )
        
        return final_response
    
    @abstractmethod
    async def receive(self) -> Message:
        """Receive a message from the channel."""
        pass
    
    @abstractmethod
    async def send(self, message: str) -> None:
        """Send a message to the channel."""
        pass
    
    def get_session_id(self) -> str:
        """Get or create session ID for this channel."""
        if self._session_id is None:
            self._session_id = self._generate_session_id()
        return self._session_id
    
    def _generate_session_id(self) -> str:
        """Generate a unique session ID."""
        return f"{self.__class__.__name__}_{uuid4().hex[:12]}"
```

### Concrete Implementation Example
```python
class ConsoleChannel(Channel):
    """Console-based channel for CLI interaction."""
    
    async def receive(self) -> Message:
        """Read from stdin."""
        text = await asyncio.get_event_loop().run_in_executor(
            None, input, "You: "
        )
        return Message(text=text, channel="console")
    
    async def send(self, message: str) -> None:
        """Write to stdout."""
        print(f"Assistant: {message}")

class TelegramChannel(Channel):
    """Telegram bot channel."""
    
    def __init__(self, bot: Bot, chat_id: int, **kwargs):
        super().__init__(**kwargs)
        self.bot = bot
        self.chat_id = chat_id
        self._session_id = f"telegram_{chat_id}"
    
    async def receive(self) -> Message:
        """Receive from Telegram."""
        update = await self.bot.get_update()
        return Message(
            text=update.message.text,
            channel="telegram",
            metadata={"chat_id": self.chat_id},
        )
    
    async def send(self, message: str) -> None:
        """Send to Telegram."""
        await self.bot.send_message(
            chat_id=self.chat_id,
            text=message,
            parse_mode="HTML",
        )
```

### Usage
```python
# Setup
sanitizer = Sanitizer(mode="ner")
mapper = PlaceholderMapper()
agent = AgentLoop(llm_provider, memory_manager, tool_executor)

# Create channel
channel = ConsoleChannel(
    sanitizer=sanitizer,
    mapper=mapper,
    agent=agent,
)

# Run
async def main():
    while True:
        message = await channel.receive()
        response = await channel.process(message.text)
        await channel.send(response)
```

## Consequences

### Positive
- ✅ DRY - common logic in base class
- ✅ Consistent behavior across channels
- ✅ Easy to add new channels
- ✅ Testable - base class can be tested once
- ✅ Single responsibility - each channel handles its protocol only

### Negative
- ⚠️ Inheritance coupling - changes to base affect all channels
- ⚠️ May need hooks for channel-specific customization

### Extension Points

Hooks for customization:
```python
class Channel(ABC):
    # ... base implementation ...
    
    def before_sanitize(self, raw_message: str) -> str:
        """Hook: Pre-process message before sanitization."""
        return raw_message
    
    def after_restore(self, restored_message: str) -> str:
        """Hook: Post-process response after restoration."""
        return restored_message
    
    async def on_error(self, error: Exception) -> None:
        """Hook: Handle errors during processing."""
        logger.error(f"Channel error: {error}")
```

## References
- Template Method Pattern: https://refactoring.guru/design-patterns/template-method
- Strategy Pattern: https://refactoring.guru/design-patterns/strategy

"""
Channel Base Class

Abstract base class defining the channel interface.
"""

import asyncio
import uuid
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any
from dataclasses import dataclass, field


@dataclass
class Message:
    """Represents a message in a channel."""
    text: str
    channel: str = "unknown"
    metadata: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=lambda: asyncio.get_event_loop().time())
    
    @classmethod
    def from_text(cls, text: str, **kwargs) -> 'Message':
        """Create a message from text."""
        return cls(text=text, **kwargs)


class Channel(ABC):
    """
    Abstract base class for all communication channels.
    
    Provides a standard processing pipeline for all channels:
    1. Receive message from user
    2. Sanitize input (replace sensitive data with placeholders)
    3. Store placeholder mappings
    4. Run agent with sanitized input
    5. Restore placeholders in response
    6. Send response to user
    
    Subclasses implement channel-specific receive/send methods.
    """
    
    def __init__(
        self,
        sanitizer: Any,  # Sanitizer instance
        mapper: Any,     # PlaceholderMapper instance
        agent: Any,      # AgentLoop instance
        session_id: Optional[str] = None,
    ):
        """
        Initialize the channel.
        
        Args:
            sanitizer: Sanitizer instance for input sanitization
            mapper: PlaceholderMapper instance for placeholder management
            agent: AgentLoop instance for agent execution
            session_id: Optional session ID (generated if not provided)
        """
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
        
        Args:
            raw_message: Raw message from user
            
        Returns:
            Processed response with placeholders restored
        """
        session_id = self.get_session_id()
        
        # Step 1: Sanitize input
        sanitized_text, mappings = self.sanitizer.sanitize(raw_message)
        
        # Step 2: Store mappings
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
        
        # Step 4: Restore placeholders
        final_response = self.mapper.restore_placeholders(
            session_id=session_id,
            text=response,
        )
        
        return final_response
    
    async def process_message(self, message: Message) -> str:
        """
        Process a Message object.
        
        Args:
            message: Message object to process
            
        Returns:
            Processed response
        """
        return await self.process(message.text)
    
    @abstractmethod
    async def receive(self) -> Message:
        """
        Receive a message from the channel.
        
        Returns:
            Message object
        """
        pass
    
    @abstractmethod
    async def send(self, message: str) -> None:
        """
        Send a message to the channel.
        
        Args:
            message: Message to send
        """
        pass
    
    def get_session_id(self) -> str:
        """
        Get or create session ID for this channel.
        
        Returns:
            Session ID string
        """
        if self._session_id is None:
            self._session_id = self._generate_session_id()
        return self._session_id
    
    def _generate_session_id(self) -> str:
        """
        Generate a unique session ID.
        
        Returns:
            Unique session ID
        """
        return f"{self.__class__.__name__.lower()}_{uuid.uuid4().hex[:12]}"
    
    # Hooks for customization
    
    def before_sanitize(self, raw_message: str) -> str:
        """
        Hook: Pre-process message before sanitization.
        
        Override in subclasses for channel-specific preprocessing.
        
        Args:
            raw_message: Raw message from user
            
        Returns:
            Preprocessed message
        """
        return raw_message
    
    def after_restore(self, restored_message: str) -> str:
        """
        Hook: Post-process response after restoration.
        
        Override in subclasses for channel-specific postprocessing.
        
        Args:
            restored_message: Response with placeholders restored
            
        Returns:
            Final response
        """
        return restored_message
    
    async def on_error(self, error: Exception) -> None:
        """
        Hook: Handle errors during processing.
        
        Override in subclasses for channel-specific error handling.
        
        Args:
            error: Exception that occurred
        """
        pass
    
    async def on_start(self) -> None:
        """
        Hook: Called when channel starts.
        
        Override in subclasses for initialization.
        """
        pass
    
    async def on_stop(self) -> None:
        """
        Hook: Called when channel stops.
        
        Override in subclasses for cleanup.
        """
        pass
    
    async def run_loop(self) -> None:
        """
        Run the channel processing loop.
        
        Continuously receives messages, processes them, and sends responses.
        """
        await self.on_start()
        
        try:
            while True:
                try:
                    # Receive message
                    message = await self.receive()
                    
                    # Pre-process
                    preprocessed = self.before_sanitize(message.text)
                    
                    # Process through pipeline
                    response = await self.process(preprocessed)
                    
                    # Post-process
                    final_response = self.after_restore(response)
                    
                    # Send response
                    await self.send(final_response)
                    
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    await self.on_error(e)
        finally:
            await self.on_stop()

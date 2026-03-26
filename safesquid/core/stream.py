"""
Streaming Core Types

Core types and protocols for streaming responses.
Gemini CLI mode: Show tool calls and progress, hide reasoning thoughts.
"""

import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Any, Optional, AsyncIterator, Protocol


class StreamEventType(str, Enum):
    """
    Stream event types.
    
    Gemini CLI Mode Visibility:
    - STATUS: ✅ Visible (e.g., "Thinking...", "Executing tool...")
    - TOOL_CALL: ✅ Visible (tool name and arguments)
    - TOOL_PROGRESS: ✅ Visible (progress updates)
    - TOOL_RESULT: ✅ Visible (summary only)
    - TOKEN: ✅ Visible (LLM output tokens)
    - DONE: ❌ Internal (completion signal)
    - THOUGHT: ❌ Hidden (reasoning process)
    - OBSERVATION: ❌ Hidden (detailed tool output)
    - ERROR: ⚠️ Conditional (visible if user-facing)
    """
    # User-visible events (Gemini CLI style)
    STATUS = "status"           # "正在思考...", "正在执行..."
    TOOL_CALL = "tool_call"     # Tool call started
    TOOL_PROGRESS = "progress"  # Tool execution progress
    TOOL_RESULT = "tool_result" # Tool execution complete (summary)
    TOKEN = "token"            # LLM token output
    
    # Internal events (hidden from UI)
    DONE = "done"              # Stream complete
    THOUGHT = "thought"        # Reasoning thought (hidden)
    OBSERVATION = "observation"# Tool observation details (hidden)
    ERROR = "error"            # Error event


@dataclass
class StreamEvent:
    """
    Represents a streaming event.
    
    Attributes:
        type: Event type
        data: Event data payload
        session_id: Session identifier
        visible: Whether this event should be shown to user (Gemini CLI mode)
        timestamp: Event timestamp (auto-generated)
        metadata: Optional additional metadata
    """
    type: StreamEventType
    data: Any
    session_id: str
    visible: bool = True
    timestamp: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)
    
    def __post_init__(self):
        """Set default visibility based on event type (Gemini CLI mode)."""
        # Hide reasoning and detailed observations by default
        if self.type in (StreamEventType.THOUGHT, StreamEventType.OBSERVATION):
            self.visible = False
        
        # Ensure timestamp is a float
        if self.timestamp is None:
            self.timestamp = time.time()
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "type": self.type.value,
            "data": self.data,
            "session_id": self.session_id,
            "visible": self.visible,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "StreamEvent":
        """Create from dictionary."""
        return cls(
            type=StreamEventType(data["type"]),
            data=data["data"],
            session_id=data["session_id"],
            visible=data.get("visible", True),
            timestamp=data.get("timestamp"),
            metadata=data.get("metadata", {}),
        )


class StreamResponse:
    """
    Streaming response wrapper.
    
    Provides both async iteration and full response collection.
    """
    
    def __init__(self, event_stream: AsyncIterator[StreamEvent]):
        """
        Initialize with event stream.
        
        Args:
            event_stream: Async iterator of stream events
        """
        self._event_stream = event_stream
        self._collected: list[StreamEvent] = []
        self._complete = False
    
    async def __aiter__(self) -> AsyncIterator[StreamEvent]:
        """Iterate over events, collecting them."""
        async for event in self._event_stream:
            self._collected.append(event)
            yield event
        self._complete = True
    
    async def get_full_response(self) -> str:
        """
        Get the complete response after stream ends.
        
        Returns:
            Concatenated token content from all visible TOKEN events
        """
        if not self._complete:
            # Collect remaining events
            async for _ in self:
                pass
        
        # Concatenate all visible tokens
        tokens = [
            event.data 
            for event in self._collected 
            if event.type == StreamEventType.TOKEN and event.visible
        ]
        return "".join(tokens)
    
    def get_visible_events(self) -> list[StreamEvent]:
        """Get all visible events (for UI display)."""
        return [e for e in self._collected if e.visible]
    
    def get_tool_calls(self) -> list[dict]:
        """Get all tool call events."""
        return [
            event.data 
            for event in self._collected 
            if event.type == StreamEventType.TOOL_CALL
        ]


class StreamingProvider(Protocol):
    """Protocol for LLM providers that support streaming."""
    
    async def chat_stream(
        self, 
        messages: list[dict[str, str]], 
        **kwargs
    ) -> AsyncIterator[str]:
        """
        Stream chat completion tokens.
        
        Args:
            messages: Chat messages
            **kwargs: Additional generation parameters
            
        Yields:
            Generated tokens (strings)
        """
        ...


# Convenience functions for creating common event types

def status_event(message: str, session_id: str, visible: bool = True) -> StreamEvent:
    """Create a status event."""
    return StreamEvent(
        type=StreamEventType.STATUS,
        data=message,
        session_id=session_id,
        visible=visible,
    )


def tool_call_event(tool_name: str, arguments: dict, session_id: str) -> StreamEvent:
    """Create a tool call event."""
    return StreamEvent(
        type=StreamEventType.TOOL_CALL,
        data={"tool_name": tool_name, "arguments": arguments},
        session_id=session_id,
        visible=True,
    )


def tool_progress_event(progress: int, message: str, session_id: str) -> StreamEvent:
    """Create a tool progress event."""
    return StreamEvent(
        type=StreamEventType.TOOL_PROGRESS,
        data={"progress": progress, "message": message},
        session_id=session_id,
        visible=True,
    )


def tool_result_event(summary: str, session_id: str) -> StreamEvent:
    """Create a tool result event."""
    return StreamEvent(
        type=StreamEventType.TOOL_RESULT,
        data={"summary": summary},
        session_id=session_id,
        visible=True,
    )


def token_event(token: str, session_id: str) -> StreamEvent:
    """Create a token event."""
    return StreamEvent(
        type=StreamEventType.TOKEN,
        data=token,
        session_id=session_id,
        visible=True,
    )


def thought_event(thought: str, session_id: str) -> StreamEvent:
    """Create a thought event (hidden by default)."""
    return StreamEvent(
        type=StreamEventType.THOUGHT,
        data=thought,
        session_id=session_id,
        visible=False,  # Hidden in Gemini CLI mode
    )


def observation_event(observation: str, session_id: str) -> StreamEvent:
    """Create an observation event (hidden by default)."""
    return StreamEvent(
        type=StreamEventType.OBSERVATION,
        data=observation,
        session_id=session_id,
        visible=False,  # Hidden in Gemini CLI mode
    )


def done_event(session_id: str) -> StreamEvent:
    """Create a done event."""
    return StreamEvent(
        type=StreamEventType.DONE,
        data=None,
        session_id=session_id,
        visible=False,
    )


def error_event(error: str, session_id: str, visible: bool = True) -> StreamEvent:
    """Create an error event."""
    return StreamEvent(
        type=StreamEventType.ERROR,
        data={"error": error},
        session_id=session_id,
        visible=visible,
    )

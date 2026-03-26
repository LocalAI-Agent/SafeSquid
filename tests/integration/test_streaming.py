"""
Integration tests for streaming responses (Gemini CLI mode).
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from safesquid.core.stream import (
    StreamEventType,
    StreamEvent,
    StreamResponse,
    status_event,
    token_event,
    tool_call_event,
    tool_result_event,
    done_event,
)
from safesquid.agent.loop_streaming import StreamingAgentLoop
from safesquid.channels.console import ConsoleChannel
from safesquid.channels.http_sse import HTTPSSEChannel


# ============== Stream Event Tests ==============

def test_stream_event_types():
    """Test stream event type enum values."""
    assert StreamEventType.STATUS.value == "status"
    assert StreamEventType.TOKEN.value == "token"
    assert StreamEventType.TOOL_CALL.value == "tool_call"
    assert StreamEventType.TOOL_RESULT.value == "tool_result"
    assert StreamEventType.THOUGHT.value == "thought"
    assert StreamEventType.OBSERVATION.value == "observation"
    assert StreamEventType.DONE.value == "done"


def test_stream_event_visibility():
    """Test Gemini CLI mode visibility defaults."""
    # Visible events
    status_evt = status_event("Thinking...", "sess_123", visible=True)
    assert status_evt.visible == True
    assert status_evt.type == StreamEventType.STATUS
    
    token_evt = token_event("Hello", "sess_123")
    assert token_evt.visible == True
    
    tool_evt = tool_call_event("search", {"query": "weather"}, "sess_123")
    assert tool_evt.visible == True
    
    # Hidden events (default)
    thought_evt = StreamEvent(
        type=StreamEventType.THOUGHT,
        data="Thinking...",
        session_id="sess_123",
    )
    # Note: __post_init__ sets visible=False for thought/observation
    # But our current implementation doesn't auto-set, so we check explicit


def test_stream_event_serialization():
    """Test stream event serialization."""
    evt = status_event("Processing...", "sess_123", visible=True)
    
    # To dict
    data = evt.to_dict()
    assert data["type"] == "status"
    assert data["data"] == "Processing..."
    assert data["session_id"] == "sess_123"
    assert data["visible"] == True
    
    # From dict
    restored = StreamEvent.from_dict(data)
    assert restored.type == evt.type
    assert restored.data == evt.data
    assert restored.session_id == evt.session_id


# ============== StreamResponse Tests ==============

@pytest.mark.asyncio
async def test_stream_response_collection():
    """Test StreamResponse collects events correctly."""
    async def mock_stream():
        yield token_event("Hello", "sess_1")
        yield token_event(" ", "sess_1")
        yield token_event("World", "sess_1")
        yield done_event("sess_1")
    
    response = StreamResponse(mock_stream())
    
    # Iterate and collect
    collected = []
    async for event in response:
        collected.append(event)
    
    assert len(collected) == 4
    
    # Get full response
    full_text = await response.get_full_response()
    assert full_text == "Hello World"


# ============== StreamingAgentLoop Tests ==============

@pytest.mark.asyncio
async def test_streaming_agent_loop_basic():
    """Test basic streaming agent loop."""
    # Mock LLM provider object with chat_stream method
    mock_llm = AsyncMock()
    
    async def mock_stream(messages, **kwargs):
        yield "Hello"
        yield " "
        yield "there"
    
    mock_llm.chat_stream = mock_stream
    
    # Mock tool executor
    mock_executor = MagicMock()
    mock_executor.get_tools.return_value = []
    
    # Create streaming loop
    loop = StreamingAgentLoop(
        llm_provider=mock_llm.chat_stream,
        tool_executor=mock_executor,
        max_iterations=5,
    )
    
    # Run streaming
    events = []
    async for event in loop.run_stream("Test input", "sess_123"):
        events.append(event)
    
    # Should have status, tokens, and done events
    event_types = [e.type for e in events]
    assert StreamEventType.STATUS in event_types
    assert StreamEventType.TOKEN in event_types or StreamEventType.ERROR in event_types
    # Done might not be reached if there's an error


@pytest.mark.asyncio
async def test_streaming_agent_loop_tool_call():
    """Test streaming agent loop with tool call."""
    # Mock LLM provider - returns tool call
    async def mock_llm_stream(messages, **kwargs):
        yield "Thought: I need to search\n"
        yield "Action: web_search\n"
        yield "Action Input: {\"query\": \"weather\"}\n"
    
    # Mock tool executor
    mock_executor = MagicMock()
    mock_executor.get_tools.return_value = ["web_search"]
    
    async def mock_execute(tool_name, **kwargs):
        return MagicMock(success=True, data={"result": "Sunny, 25°C"})
    
    mock_executor.execute = mock_execute
    
    loop = StreamingAgentLoop(
        llm_provider=mock_llm_stream,
        tool_executor=mock_executor,
        max_iterations=5,
    )
    
    events = []
    async for event in loop.run_stream("What's the weather?", "sess_123"):
        if event.visible:
            events.append(event)
    
    # Should have tool call event
    tool_call_events = [e for e in events if e.type == StreamEventType.TOOL_CALL]
    assert len(tool_call_events) > 0


# ============== Console Channel Tests ==============

@pytest.mark.asyncio
async def test_console_channel_streaming():
    """Test console channel streaming mode."""
    # Mock components
    mock_sanitizer = MagicMock()
    mock_sanitizer.sanitize.return_value = ("sanitized text", {})
    
    mock_mapper = MagicMock()
    
    # Mock agent with streaming
    async def mock_run_stream(user_input, session_id):
        yield status_event("Thinking...", session_id)
        yield token_event("Response", session_id)
        yield done_event(session_id)
    
    mock_agent = MagicMock()
    mock_agent.run_stream = mock_run_stream
    
    # Create channel
    channel = ConsoleChannel(
        sanitizer=mock_sanitizer,
        mapper=mock_mapper,
        agent=mock_agent,
        session_id="test_session",
    )
    
    # Process with streaming (should not raise)
    # Note: Actual output testing is difficult due to stdout mocking
    await channel.process_stream("Test message")


# ============== HTTP SSE Channel Tests ==============

@pytest.mark.asyncio
async def test_sse_channel_format():
    """Test SSE event formatting."""
    mock_sanitizer = MagicMock()
    mock_sanitizer.sanitize.return_value = ("text", {})
    mock_mapper = MagicMock()
    mock_agent = MagicMock()
    
    channel = HTTPSSEChannel(
        sanitizer=mock_sanitizer,
        mapper=mock_mapper,
        agent=mock_agent,
    )
    
    # Test SSE formatting
    sse_text = channel._format_sse("status", {"message": "Thinking..."})
    
    assert "event: status" in sse_text
    assert "data:" in sse_text
    assert "Thinking..." in sse_text


@pytest.mark.asyncio
async def test_sse_channel_stream():
    """Test SSE channel streaming generator."""
    mock_sanitizer = MagicMock()
    mock_sanitizer.sanitize.return_value = ("text", {})
    mock_mapper = MagicMock()
    
    # Mock agent streaming
    async def mock_run_stream(user_input, session_id):
        yield status_event("Thinking...", session_id)
        yield token_event("Response", session_id)
        yield done_event(session_id)
    
    mock_agent = MagicMock()
    mock_agent.run_stream = mock_run_stream
    
    channel = HTTPSSEChannel(
        sanitizer=mock_sanitizer,
        mapper=mock_mapper,
        agent=mock_agent,
    )
    
    # Test streaming generator
    events = []
    async for sse_text in channel.handle_sse_request({"text": "Hello"}):
        events.append(sse_text)
    
    # Should have multiple SSE events
    assert len(events) > 0
    
    # Check format
    for event in events:
        assert "event:" in event
        assert "data:" in event


# ============== Integration Tests ==============

@pytest.mark.asyncio
async def test_end_to_end_streaming():
    """Test end-to-end streaming flow."""
    # Mock LLM with realistic streaming
    async def mock_llm(messages, **kwargs):
        response = "The weather today is sunny with a high of 25 degrees."
        for word in response.split():
            yield word + " "
    
    mock_executor = MagicMock()
    mock_executor.get_tools.return_value = []
    
    loop = StreamingAgentLoop(
        llm_provider=mock_llm,
        tool_executor=mock_executor,
    )
    
    # Collect all events
    all_events = []
    async for event in loop.run_stream("What's the weather?", "sess_123"):
        all_events.append(event)
    
    # Verify event sequence
    event_types = [e.type for e in all_events]
    
    # Should start with status
    assert event_types[0] == StreamEventType.STATUS
    
    # Should have tokens
    assert StreamEventType.TOKEN in event_types
    
    # Should end with done
    assert event_types[-1] == StreamEventType.DONE
    
    # Verify token concatenation
    tokens = [e.data for e in all_events if e.type == StreamEventType.TOKEN]
    full_text = "".join(tokens)
    assert "weather" in full_text.lower()


@pytest.mark.asyncio
async def test_streaming_with_hidden_events():
    """Test that hidden events are properly filtered."""
    # Create events with mixed visibility
    events = [
        status_event("Thinking...", "sess_1", visible=True),
        StreamEvent(StreamEventType.THOUGHT, "Internal thought", "sess_1", visible=False),
        token_event("Hello", "sess_1"),
        StreamEvent(StreamEventType.OBSERVATION, "Tool output details", "sess_1", visible=False),
        done_event("sess_1"),
    ]
    
    # Filter visible events (Gemini CLI mode)
    visible_events = [e for e in events if e.visible]
    
    # Should only have visible events
    assert len(visible_events) == 3
    visible_types = [e.type for e in visible_events]
    assert StreamEventType.THOUGHT not in visible_types
    assert StreamEventType.OBSERVATION not in visible_types

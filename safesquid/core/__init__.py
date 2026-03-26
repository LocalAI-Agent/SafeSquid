"""
SafeSquid Core

Core types and utilities for SafeSquid.
"""

from .stream import (
    StreamEventType,
    StreamEvent,
    StreamResponse,
    StreamingProvider,
    status_event,
    tool_call_event,
    tool_progress_event,
    tool_result_event,
    token_event,
    thought_event,
    observation_event,
    done_event,
    error_event,
)

__all__ = [
    # Types
    "StreamEventType",
    "StreamEvent",
    "StreamResponse",
    "StreamingProvider",
    # Event factories
    "status_event",
    "tool_call_event",
    "tool_progress_event",
    "tool_result_event",
    "token_event",
    "thought_event",
    "observation_event",
    "done_event",
    "error_event",
]

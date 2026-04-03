"""
HTTP SSE Channel

Server-Sent Events (SSE) channel for streaming responses.
Gemini CLI mode: Real-time streaming over HTTP.
"""

import asyncio
import json
import logging
from typing import Any, Dict, Optional

from .base import Channel, Message
from ..core.stream import StreamEvent, StreamEventType


logger = logging.getLogger(__name__)


class HTTPSSEChannel(Channel):
    """
    HTTP Server-Sent Events channel for streaming responses.
    
    Provides real-time streaming over standard HTTP:
    - No WebSocket required
    - Browser native support via EventSource
    - Firewall friendly (uses standard HTTP ports)
    
    Gemini CLI mode output:
    - status: Status updates ("Thinking...", "Executing tool...")
    - tool_call: Tool invocation details
    - token: Individual tokens for typewriter effect
    - done: Stream complete marker
    """
    
    def __init__(
        self,
        sanitizer: Any,
        mapper: Any,
        agent: Any,
        session_id: Optional[str] = None,
    ):
        """
        Initialize HTTP SSE channel.
        
        Args:
            sanitizer: Sanitizer instance
            mapper: PlaceholderMapper instance
            agent: AgentLoop instance (should have run_stream method)
            session_id: Optional session ID
        """
        super().__init__(sanitizer, mapper, agent, session_id)
        self._request_data: Optional[Dict[str, Any]] = None
        self._response_queue: asyncio.Queue = asyncio.Queue()
    
    async def receive(self) -> Message:
        """Receive is not used in HTTP SSE pattern."""
        raise NotImplementedError("HTTP SSE channel uses request/response pattern")
    
    async def send(self, message: str) -> None:
        """Send is not used in HTTP SSE pattern."""
        raise NotImplementedError("HTTP SSE channel uses streaming pattern")
    
    async def handle_sse_request(self, request_data: Dict[str, Any]) -> Any:
        """
        Handle an SSE streaming request.
        
        This method should be called from your web framework handler.
        Returns an async generator for SSE events.
        
        Args:
            request_data: Request data with 'text' field
            
        Yields:
            SSE-formatted strings
        """
        self._request_data = request_data
        session_id = self.get_session_id()
        
        try:
            # Send initial connection event
            yield self._format_sse("connected", {"session_id": session_id})
            
            # Get user input
            user_input = request_data.get("text", "")
            
            # Sanitize input
            sanitized_text, mappings = self.sanitizer.sanitize(user_input)
            
            # Store mappings
            for placeholder, info in mappings.items():
                self.mapper.add_mapping(
                    session_id=session_id,
                    placeholder=placeholder,
                    value=info["value"],
                    category=info["category"],
                )
            
            # Check if agent has streaming support
            if hasattr(self.agent, 'run_stream'):
                async for event in self.agent.run_stream(
                    user_input=sanitized_text,
                    session_id=session_id,
                ):
                    # Skip hidden events
                    if not event.visible:
                        continue
                    
                    # Format and yield SSE event
                    yield self._format_sse(
                        event.type.value,
                        {
                            "data": event.data,
                            "session_id": event.session_id,
                            "timestamp": event.timestamp,
                        }
                    )
            else:
                # Fallback to non-streaming mode
                response = await self.process(user_input)
                yield self._format_sse("response", {"text": response})
            
            # Send done marker
            yield self._format_sse("done", {"session_id": session_id})
            
        except Exception as e:
            logger.error(f"SSE streaming error: {e}")
            yield self._format_sse("error", {"error": str(e)})
    
    def _format_sse(self, event_type: str, data: Any) -> str:
        """
        Format data as Server-Sent Event.
        
        SSE format:
        event: <event_type>
        data: <json_data>
        
        Args:
            event_type: Event type string
            data: Data to serialize as JSON
            
        Returns:
            SSE-formatted string
        """
        event_line = f"event: {event_type}\n"
        data_line = f"data: {json.dumps(data)}\n\n"
        return event_line + data_line
    
    def create_starlette_response(self, request_data: Dict[str, Any]) -> Any:
        """
        Create a Starlette/FastAPI StreamingResponse.
        
        Usage:
            from safesquid.channels import HTTPSSEChannel
            
            @app.post("/chat/stream")
            async def chat_stream(request: Request):
                channel = HTTPSSEChannel(sanitizer, mapper, agent)
                data = await request.json()
                return channel.create_starlette_response(data)
        
        Args:
            request_data: Request data dictionary
            
        Returns:
            Starlette StreamingResponse
        """
        from starlette.responses import StreamingResponse
        
        return StreamingResponse(
            self.handle_sse_request(request_data),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # Disable nginx buffering
            }
        )
    
    def create_fastapi_response(self, request_data: Dict[str, Any]) -> Any:
        """
        Create a FastAPI StreamingResponse.
        
        Alias for create_starlette_response for FastAPI users.
        
        Args:
            request_data: Request data dictionary
            
        Returns:
            FastAPI StreamingResponse
        """
        return self.create_starlette_response(request_data)


# Convenience function for creating SSE routes

def setup_sse_route(app: Any, sanitizer: Any, mapper: Any, agent: Any, path: str = "/chat/stream") -> None:
    """
    Set up an SSE streaming route for FastAPI/Starlette.
    
    Usage:
        from fastapi import FastAPI
        from safesquid.channels.http_sse import setup_sse_route
        
        app = FastAPI()
        setup_sse_route(app, sanitizer, mapper, agent)
    
    Args:
        app: FastAPI or Starlette application
        sanitizer: Sanitizer instance
        mapper: PlaceholderMapper instance
        agent: AgentLoop instance
        path: Route path (default: /chat/stream)
    """
    from starlette.responses import StreamingResponse
    from starlette.requests import Request
    
    @app.post(path)
    async def sse_handler(request: Request):
        channel = HTTPSSEChannel(sanitizer, mapper, agent)
        data = await request.json()
        return channel.create_starlette_response(data)

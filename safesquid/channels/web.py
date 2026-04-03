"""
Web Channel

HTTP/WebSocket-based channel for web interface integration.
Supports streaming responses (Gemini CLI mode).
"""

import asyncio
import json
import logging
from typing import Any, AsyncIterator, Dict, Optional, Callable
from dataclasses import dataclass

from .base import Channel, Message
from ..core.stream import StreamEvent, StreamEventType


logger = logging.getLogger(__name__)


@dataclass
class WebMessage(Message):
    """Extended message for web channel."""
    connection_id: str = ""
    message_type: str = "text"  # "text", "file", "command"
    metadata: Dict[str, Any] = None

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class WebChannel(Channel):
    """
    Web-based channel for HTTP/WebSocket interaction.

    This is a base implementation that can be extended for specific
    web frameworks (FastAPI, Flask, etc.).
    """

    def __init__(
        self,
        sanitizer: Any,
        mapper: Any,
        agent: Any,
        session_id: Optional[str] = None,
        send_callback: Optional[Callable] = None,
        receive_queue: Optional[asyncio.Queue] = None,
    ):
        """
        Initialize the web channel.

        Args:
            sanitizer: Sanitizer instance
            mapper: PlaceholderMapper instance
            agent: AgentLoop instance
            session_id: Optional session ID
            send_callback: Async callback for sending messages
            receive_queue: Queue for receiving messages
        """
        super().__init__(sanitizer, mapper, agent, session_id)
        self._send_callback = send_callback
        self._receive_queue = receive_queue or asyncio.Queue()
        self._connections: Dict[str, Any] = {}

    async def receive(self) -> Message:
        """Receive a message from the queue."""
        data = await self._receive_queue.get()
        return WebMessage(
            text=data.get("text", ""),
            channel="web",
            connection_id=data.get("connection_id", ""),
            message_type=data.get("type", "text"),
            metadata=data.get("metadata", {}),
        )

    async def send(self, message: str) -> None:
        """Send a message via the callback."""
        if self._send_callback:
            await self._send_callback(message)
        else:
            logger.warning("No send callback configured")

    async def send_to_connection(self, connection_id: str, message: str) -> None:
        """
        Send a message to a specific connection.

        Args:
            connection_id: Connection identifier
            message: Message to send
        """
        if connection_id in self._connections:
            callback = self._connections[connection_id]
            await callback(message)

    def register_connection(
        self,
        connection_id: str,
        send_callback: Callable,
    ) -> None:
        """
        Register a new connection.

        Args:
            connection_id: Connection identifier
            send_callback: Async callback to send messages to this connection
        """
        self._connections[connection_id] = send_callback
        logger.debug(f"Registered web connection: {connection_id}")

    def unregister_connection(self, connection_id: str) -> bool:
        """
        Unregister a connection.

        Args:
            connection_id: Connection identifier

        Returns:
            True if unregistered, False if not found
        """
        if connection_id in self._connections:
            del self._connections[connection_id]
            logger.debug(f"Unregistered web connection: {connection_id}")
            return True
        return False

    async def broadcast(self, message: str) -> None:
        """
        Broadcast a message to all connections.

        Args:
            message: Message to broadcast
        """
        tasks = []
        for connection_id, callback in self._connections.items():
            tasks.append(callback(message))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def put_message(self, data: Dict[str, Any]) -> None:
        """
        Put a message into the receive queue.

        Args:
            data: Message data dictionary
        """
        await self._receive_queue.put(data)


class WebSocketChannel(WebChannel):
    """
    WebSocket-specific channel implementation.

    Can be used with any ASGI-compatible WebSocket server.
    """

    def __init__(
        self,
        sanitizer: Any,
        mapper: Any,
        agent: Any,
        websocket: Any,
        session_id: Optional[str] = None,
    ):
        """
        Initialize WebSocket channel.

        Args:
            sanitizer: Sanitizer instance
            mapper: PlaceholderMapper instance
            agent: AgentLoop instance
            websocket: WebSocket connection object
            session_id: Optional session ID
        """
        self._websocket = websocket
        self._connection_id = id(websocket)

        super().__init__(
            sanitizer=sanitizer,
            mapper=mapper,
            agent=agent,
            session_id=session_id or f"ws_{self._connection_id}",
            send_callback=self._ws_send,
            receive_queue=asyncio.Queue(),
        )

        # Register this connection
        self.register_connection(self._connection_id, self._ws_send)

    async def _ws_send(self, message: str) -> None:
        """Send message via WebSocket."""
        try:
            await self._websocket.send_json({
                "type": "response",
                "text": message,
                "session_id": self.get_session_id(),
            })
        except Exception as e:
            logger.error(f"WebSocket send error: {e}")
            raise

    async def process_stream(self, raw_message: str) -> None:
        """
        Process message with streaming output (Gemini CLI mode).
        
        Sends WebSocket messages for each event type:
        - status: Status updates
        - tool_call: Tool invocation
        - token: Individual tokens for typewriter effect
        - done: Stream complete
        """
        session_id = self.get_session_id()
        
        # Sanitize input
        sanitized_text, mappings = self.sanitizer.sanitize(raw_message)
        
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
                
                # Build WebSocket message
                ws_message = {
                    "type": event.type.value,
                    "session_id": session_id,
                    "timestamp": event.timestamp,
                }
                
                # Add event-specific data
                if event.type == StreamEventType.STATUS:
                    ws_message["status"] = event.data
                
                elif event.type == StreamEventType.TOOL_CALL:
                    ws_message["tool_name"] = event.data.get("tool_name")
                    ws_message["arguments"] = event.data.get("arguments")
                
                elif event.type == StreamEventType.TOOL_PROGRESS:
                    ws_message["progress"] = event.data.get("progress")
                    ws_message["message"] = event.data.get("message")
                
                elif event.type == StreamEventType.TOOL_RESULT:
                    ws_message["summary"] = event.data.get("summary")
                
                elif event.type == StreamEventType.TOKEN:
                    ws_message["token"] = event.data
                
                elif event.type == StreamEventType.ERROR:
                    ws_message["error"] = event.data.get("error")
                
                # Send via WebSocket
                await self._websocket.send_json(ws_message)
            
            # Send done marker
            await self._websocket.send_json({
                "type": "done",
                "session_id": session_id,
            })
        
        else:
            # Fallback to non-streaming mode
            response = await self.process(raw_message)
            await self._websocket.send_json({
                "type": "response",
                "text": response,
                "session_id": session_id,
            })
            raise

    async def receive(self) -> Message:
        """Receive message from WebSocket."""
        try:
            data = await self._websocket.receive_json()
            return WebMessage(
                text=data.get("text", ""),
                channel="websocket",
                connection_id=self._connection_id,
                message_type=data.get("type", "text"),
                metadata=data.get("metadata", {}),
            )
        except Exception as e:
            logger.error(f"WebSocket receive error: {e}")
            raise

    async def on_stop(self) -> None:
        """Cleanup on channel stop."""
        self.unregister_connection(self._connection_id)
        await super().on_stop()


# HTTP Channel for request/response pattern

class HTTPChannel(Channel):
    """
    HTTP request/response channel.

    For synchronous HTTP interactions.
    """

    def __init__(
        self,
        sanitizer: Any,
        mapper: Any,
        agent: Any,
        session_id: Optional[str] = None,
    ):
        """
        Initialize HTTP channel.

        Args:
            sanitizer: Sanitizer instance
            mapper: PlaceholderMapper instance
            agent: AgentLoop instance
            session_id: Optional session ID
        """
        super().__init__(sanitizer, mapper, agent, session_id)
        self._request_data: Optional[Dict[str, Any]] = None

    async def receive(self) -> Message:
        """Receive is not used in HTTP request/response pattern."""
        raise NotImplementedError("HTTP channel uses request/response pattern")

    async def send(self, message: str) -> None:
        """Send is not used in HTTP request/response pattern."""
        raise NotImplementedError("HTTP channel uses request/response pattern")

    async def handle_request(self, request_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handle an HTTP request.

        Args:
            request_data: Request data dictionary

        Returns:
            Response data dictionary
        """
        self._request_data = request_data
        user_input = request_data.get("text", "")

        # Process through pipeline
        response = await self.process(user_input)

        return {
            "text": response,
            "session_id": self.get_session_id(),
            "status": "success",
        }

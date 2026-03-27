"""
Message Bus

Internal message routing system for inter-component communication.
"""

import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional, Set
from dataclasses import dataclass, field
from enum import Enum
import uuid


logger = logging.getLogger(__name__)


class MessageType(Enum):
    """Types of messages in the bus."""
    USER_INPUT = "user_input"
    AGENT_RESPONSE = "agent_response"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    MEMORY_UPDATE = "memory_update"
    SYSTEM_EVENT = "system_event"
    CUSTOM = "custom"


@dataclass
class Message:
    """Represents a message on the bus."""
    type: MessageType
    payload: Dict[str, Any]
    source: str = "unknown"
    target: Optional[str] = None
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: Optional[str] = None
    timestamp: float = field(default_factory=lambda: asyncio.get_event_loop().time())

    def reply(self, message_type: MessageType, payload: Dict[str, Any]) -> 'Message':
        """Create a reply message with the same correlation ID."""
        return Message(
            type=message_type,
            payload=payload,
            source=self.target or "unknown",
            target=self.source,
            correlation_id=self.message_id,
        )


class MessageBus:
    """
    Async message bus for inter-component communication.

    Features:
    - Publish/subscribe pattern
    - Typed messages
    - Correlation ID tracking
    - Async message handling
    """

    def __init__(self):
        self._subscribers: Dict[MessageType, Dict[str, Callable]] = {}
        self._global_subscribers: Dict[str, Callable] = {}
        self._message_history: List[Message] = []
        self._max_history = 1000

    def subscribe(
        self,
        message_type: MessageType,
        handler: Callable[[Message], Any],
        subscriber_id: Optional[str] = None,
    ) -> str:
        """
        Subscribe to a message type.

        Args:
            message_type: Type of messages to subscribe to
            handler: Async or sync handler function
            subscriber_id: Optional subscriber identifier

        Returns:
            Subscriber ID
        """
        if subscriber_id is None:
            subscriber_id = str(uuid.uuid4())

        if message_type not in self._subscribers:
            self._subscribers[message_type] = {}

        self._subscribers[message_type][subscriber_id] = handler
        logger.debug(f"Subscribed {subscriber_id} to {message_type.value}")

        return subscriber_id

    def subscribe_all(self, handler: Callable[[Message], Any]) -> str:
        """
        Subscribe to all messages.

        Args:
            handler: Handler function

        Returns:
            Subscriber ID
        """
        subscriber_id = str(uuid.uuid4())
        self._global_subscribers[subscriber_id] = handler
        return subscriber_id

    def unsubscribe(self, subscriber_id: str) -> bool:
        """
        Unsubscribe a handler.

        Args:
            subscriber_id: Subscriber ID to remove

        Returns:
            True if removed, False if not found
        """
        # Check type-specific subscriptions
        for msg_type in self._subscribers:
            if subscriber_id in self._subscribers[msg_type]:
                del self._subscribers[msg_type][subscriber_id]
                return True

        # Check global subscriptions
        if subscriber_id in self._global_subscribers:
            del self._global_subscribers[subscriber_id]
            return True

        return False

    async def publish(self, message: Message) -> List[Any]:
        """
        Publish a message to all subscribers.

        Args:
            message: Message to publish

        Returns:
            List of handler results
        """
        # Store in history
        self._message_history.append(message)
        if len(self._message_history) > self._max_history:
            self._message_history.pop(0)

        results = []

        # Call global subscribers
        for handler in self._global_subscribers.values():
            try:
                result = self._call_handler(handler, message)
                if asyncio.iscoroutine(result):
                    result = await result
                results.append(result)
            except Exception as e:
                logger.error(f"Global handler error: {e}")

        # Call type-specific subscribers
        if message.type in self._subscribers:
            for handler in self._subscribers[message.type].values():
                try:
                    result = self._call_handler(handler, message)
                    if asyncio.iscoroutine(result):
                        result = await result
                    results.append(result)
                except Exception as e:
                    logger.error(f"Handler error for {message.type.value}: {e}")

        return results

    def _call_handler(self, handler: Callable, message: Message) -> Any:
        """Call a handler (sync or async)."""
        return handler(message)

    async def request_response(
        self,
        message: Message,
        timeout: float = 30.0,
    ) -> Optional[Message]:
        """
        Send a request and wait for a response.

        Args:
            message: Request message
            timeout: Timeout in seconds

        Returns:
            Response message or None
        """
        response_event = asyncio.Event()
        response: Optional[Message] = None

        def response_handler(msg: Message) -> None:
            nonlocal response
            if msg.correlation_id == message.message_id:
                response = msg
                response_event.set()

        # Subscribe to responses
        sub_id = self.subscribe(MessageType.AGENT_RESPONSE, response_handler)

        try:
            # Publish request
            await self.publish(message)

            # Wait for response
            await asyncio.wait_for(response_event.wait(), timeout=timeout)
            return response
        except asyncio.TimeoutError:
            logger.warning(f"Request-response timeout for {message.type.value}")
            return None
        finally:
            self.unsubscribe(sub_id)

    def get_history(
        self,
        message_type: Optional[MessageType] = None,
        limit: int = 100,
    ) -> List[Message]:
        """
        Get message history.

        Args:
            message_type: Optional type filter
            limit: Maximum messages to return

        Returns:
            List of messages
        """
        if message_type is None:
            return self._message_history[-limit:]

        return [
            m for m in self._message_history
            if m.type == message_type
        ][-limit:]

    def clear_history(self) -> None:
        """Clear message history."""
        self._message_history.clear()


class EventBus:
    """
    Simple event bus for system-wide events.

    Lighter weight than MessageBus, for simple event notifications.
    """

    def __init__(self):
        self._listeners: Dict[str, List[Callable]] = {}

    def on(self, event: str, handler: Callable) -> None:
        """Register an event listener."""
        if event not in self._listeners:
            self._listeners[event] = []
        self._listeners[event].append(handler)

    def off(self, event: str, handler: Callable) -> bool:
        """Remove an event listener."""
        if event not in self._listeners:
            return False
        if handler in self._listeners[event]:
            self._listeners[event].remove(handler)
            return True
        return False

    def has_listeners(self, event: str) -> bool:
        """Check if event has listeners."""
        return event in self._listeners and len(self._listeners[event]) > 0

    def listener_count(self, event: str) -> int:
        """Get number of listeners for an event."""
        return len(self._listeners.get(event, []))

    async def emit(self, event: str, *args: Any, **kwargs: Any) -> None:
        """Emit an event to all listeners."""
        if event not in self._listeners:
            return

        for handler in self._listeners[event]:
            try:
                result = handler(*args, **kwargs)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                logger.error(f"Event handler error for {event}: {e}")

    def clear(self, event: Optional[str] = None) -> None:
        """Clear event listeners."""
        if event:
            self._listeners.pop(event, None)
        else:
            self._listeners.clear()

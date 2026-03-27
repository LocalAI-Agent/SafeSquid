"""
SafeSquid Bus - Message Routing System

Provides simplified event bus functionality:
- EventBus: Global event bus singleton
- on: Register event handler
- off: Remove event handler
- emit: Emit event (async)
- get_event_bus: Get the global event bus instance
"""

from .message_bus import MessageBus, EventBus, Message, MessageType

# Global event bus instance
_event_bus_instance = None


def get_event_bus() -> EventBus:
    """Get the global event bus instance."""
    global _event_bus_instance
    if _event_bus_instance is None:
        _event_bus_instance = EventBus()
    return _event_bus_instance


def on(event_type: str, handler):
    """Register an event handler."""
    bus = get_event_bus()
    bus.on(event_type, handler)


def off(event_type: str, handler):
    """Remove an event handler."""
    bus = get_event_bus()
    bus.off(event_type, handler)


async def emit(event_type: str, data=None):
    """Emit an event (async)."""
    bus = get_event_bus()
    await bus.emit(event_type, data)


__all__ = [
    "MessageBus",
    "EventBus",
    "Message",
    "MessageType",
    "get_event_bus",
    "on",
    "off",
    "emit",
]

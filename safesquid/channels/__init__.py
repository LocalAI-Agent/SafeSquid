"""
SafeSquid Channels - Communication Channel Integrations

Supports multiple channel types: console, web, WebSocket, HTTP.
"""

from .base import Channel, Message
from .console import ConsoleChannel
from .web import WebChannel, WebSocketChannel, HTTPChannel, WebMessage

__all__ = [
    "Channel",
    "Message",
    "ConsoleChannel",
    "WebChannel",
    "WebSocketChannel",
    "HTTPChannel",
    "WebMessage",
]

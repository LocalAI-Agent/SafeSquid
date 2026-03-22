"""
SafeSquid MCP - Model Context Protocol Client

Connects to MCP servers (local or cloud) for tool execution.
"""

from .client import MCPClient

__all__ = [
    "MCPClient",
]

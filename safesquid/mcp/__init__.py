"""
SafeSquid MCP - Model Context Protocol Client

Connects to MCP servers (local or cloud) for tool execution.
"""

from .client import MCPClient, MCPServer
from .servers import MCP_SERVERS, DEFAULT_CONFIG_YAML

__all__ = [
    "MCPClient",
    "MCPServer",
    "MCP_SERVERS",
    "DEFAULT_CONFIG_YAML",
]

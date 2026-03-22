"""
MCP Client

Client for Model Context Protocol (MCP) servers.
Supports both stdio (local) and SSE (cloud) transports.
"""

import logging
from typing import Any, Dict, List, Optional
from dataclasses import dataclass
import httpx


logger = logging.getLogger(__name__)


@dataclass
class MCPServer:
    """MCP server configuration."""
    name: str
    transport: str  # "stdio" or "sse"
    command: Optional[str] = None
    args: Optional[List[str]] = None
    url: Optional[str] = None
    headers: Optional[Dict[str, str]] = None


class MCPClient:
    """
    Client for MCP servers.
    
    Features:
    - Multiple transport support (stdio, SSE)
    - Server connection management
    - Tool invocation
    """
    
    def __init__(self):
        self._servers: Dict[str, MCPServer] = {}
        self._http_client: Optional[httpx.AsyncClient] = None
    
    def add_server(self, name: str, config: Dict[str, Any]) -> None:
        """
        Add an MCP server configuration.
        
        Args:
            name: Server name
            config: Server configuration
        """
        server = MCPServer(
            name=name,
            transport=config.get("transport", "sse"),
            command=config.get("command"),
            args=config.get("args", []),
            url=config.get("url"),
            headers=config.get("headers", {}),
        )
        self._servers[name] = server
        logger.info(f"Added MCP server: {name} ({server.transport})")
    
    def remove_server(self, name: str) -> None:
        """Remove a server."""
        if name in self._servers:
            del self._servers[name]
    
    async def _get_http_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(timeout=30.0)
        return self._http_client
    
    async def call_tool(self, server_name: str, tool_name: str,
                        arguments: Dict[str, Any]) -> Any:
        """
        Call a tool on an MCP server.
        
        Args:
            server_name: Server name
            tool_name: Tool name
            arguments: Tool arguments
            
        Returns:
            Tool result
        """
        server = self._servers.get(server_name)
        if not server:
            raise ValueError(f"Unknown server: {server_name}")
        
        if server.transport == "sse":
            return await self._call_sse(server, tool_name, arguments)
        elif server.transport == "stdio":
            return await self._call_stdio(server, tool_name, arguments)
        else:
            raise ValueError(f"Unknown transport: {server.transport}")
    
    async def _call_sse(self, server: MCPServer, tool_name: str,
                        arguments: Dict[str, Any]) -> Any:
        """Call tool via SSE transport."""
        client = await self._get_http_client()
        
        url = server.url
        if not url:
            raise ValueError(f"SSE server {server.name} has no URL")
        
        # Build request
        request_data = {
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments,
            }
        }
        
        headers = {"Content-Type": "application/json"}
        if server.headers:
            headers.update(server.headers)
        
        try:
            response = await client.post(url, json=request_data, headers=headers)
            response.raise_for_status()
            result = response.json()
            return result.get("result")
        except httpx.HTTPError as e:
            logger.error(f"MCP SSE call failed: {e}")
            raise
    
    async def _call_stdio(self, server: MCPServer, tool_name: str,
                          arguments: Dict[str, Any]) -> Any:
        """
        Call tool via stdio transport.
        
        Note: This is a stub. Full implementation requires subprocess management.
        """
        # For stdio transport, we would spawn a subprocess
        # and communicate via stdin/stdout
        # This is a simplified version
        
        logger.warning(f"stdio transport not fully implemented for {server.name}")
        
        # TODO: Implement proper stdio transport with subprocess
        # For now, return a placeholder
        return {"result": "stdio transport not implemented"}
    
    async def list_tools(self, server_name: str) -> List[Dict[str, Any]]:
        """
        List available tools on a server.

        Args:
            server_name: Server name

        Returns:
            List of tool definitions (empty if server not found)
        """
        server = self._servers.get(server_name)
        if not server:
            return []  # Return empty list for unknown servers

        if server.transport == "sse":
            return await self._list_tools_sse(server)
        else:
            return []
    
    async def _list_tools_sse(self, server: MCPServer) -> List[Dict[str, Any]]:
        """List tools via SSE transport."""
        client = await self._get_http_client()
        
        request_data = {"method": "tools/list"}
        headers = {"Content-Type": "application/json"}
        if server.headers:
            headers.update(server.headers)
        
        try:
            response = await client.post(
                server.url or "",
                json=request_data,
                headers=headers
            )
            response.raise_for_status()
            result = response.json()
            return result.get("tools", [])
        except httpx.HTTPError as e:
            logger.error(f"MCP list tools failed: {e}")
            return []
    
    async def close(self) -> None:
        """Close the client."""
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

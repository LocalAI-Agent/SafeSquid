"""
MCP Client

Client for Model Context Protocol (MCP) servers.
Supports both stdio (local) and SSE (cloud) transports.
"""

import asyncio
import json
import logging
import subprocess
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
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
    env: Optional[Dict[str, str]] = None
    _process: Optional[asyncio.subprocess.Process] = field(default=None, repr=False)
    _read_task: Optional[asyncio.Task] = field(default=None, repr=False)
    _write_stream: Optional[asyncio.StreamWriter] = field(default=None, repr=False)
    _read_stream: Optional[asyncio.StreamReader] = field(default=None, repr=False)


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

        Uses JSON-RPC 2.0 protocol for communication with the MCP server.
        """
        # Start the process if not already running
        if server._process is None:
            await self._start_stdio_server(server)

        # Build JSON-RPC request
        request_id = f"req_{tool_name}_{asyncio.get_event_loop().time()}"
        request = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments,
            }
        }

        try:
            # Send request
            await self._write_stdio_request(server, request)

            # Read response
            response = await self._read_stdio_response(server, request_id)

            return response.get("result")

        except Exception as e:
            logger.error(f"MCP stdio call failed: {e}")
            raise

    async def _start_stdio_server(self, server: MCPServer) -> None:
        """Start a stdio MCP server process."""
        if not server.command:
            raise ValueError(f"stdio server {server.name} has no command")

        # Prepare environment
        env = None
        if server.env:
            import os
            env = os.environ.copy()
            for key, value in server.env.items():
                # Substitute environment variables
                if value.startswith("${") and value.endswith("}"):
                    var_name = value[2:-1]
                    env[key] = os.environ.get(var_name, "")
                else:
                    env[key] = value

        try:
            # Start subprocess
            server._process = await asyncio.create_subprocess_exec(
                server.command,
                *(server.args or []),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )

            logger.info(f"Started stdio MCP server: {server.name}")

            # Start reader task
            server._read_task = asyncio.create_task(
                self._stdio_reader_loop(server),
                name=f"mcp-stdio-{server.name}",
            )

        except Exception as e:
            logger.error(f"Failed to start stdio server {server.name}: {e}")
            raise

    async def _write_stdio_request(
        self,
        server: MCPServer,
        request: Dict[str, Any],
    ) -> None:
        """Write a JSON-RPC request to the stdio server."""
        if not server._process or not server._process.stdin:
            raise RuntimeError(f"stdio server {server.name} is not running")

        # JSON-RPC message format (newline-delimited JSON)
        message = json.dumps(request) + "\n"

        server._process.stdin.write(message.encode('utf-8'))
        await server._process.stdin.drain()

    async def _stdio_reader_loop(self, server: MCPServer) -> None:
        """Background task to read responses from stdio server."""
        if not server._process or not server._process.stdout:
            return

        buffer = ""

        try:
            while True:
                chunk = await server._process.stdout.read(4096)
                if not chunk:
                    # Process exited
                    break

                buffer += chunk.decode('utf-8')

                # Process complete lines
                while "\n" in buffer:
                    line, buffer = buffer.split("\n", 1)
                    if line.strip():
                        await self._handle_stdio_message(server, line)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"stdio reader error: {e}")

    async def _handle_stdio_message(
        self,
        server: MCPServer,
        line: str,
    ) -> None:
        """Handle a message from the stdio server."""
        try:
            message = json.loads(line)
            # Store response for correlation
            # This is simplified - a full implementation would use a response queue
            server._last_response = message
        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON from stdio server: {line}")

    async def _read_stdio_response(
        self,
        server: MCPServer,
        request_id: str,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        """Wait for and read a response from the stdio server."""
        start_time = asyncio.get_event_loop().time()

        while True:
            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed > timeout:
                raise TimeoutError(f"stdio server {server.name} did not respond")

            if hasattr(server, '_last_response'):
                response = server._last_response
                del server._last_response

                if response.get("id") == request_id:
                    return response

            await asyncio.sleep(0.1)
    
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
        """Close the client and all connected servers."""
        # Close stdio servers
        for server in self._servers.values():
            if server.transport == "stdio":
                await self._close_stdio_server(server)

        # Close HTTP client
        if self._http_client:
            await self._http_client.aclose()
            self._http_client = None

        logger.info("MCP client closed")

    async def _close_stdio_server(self, server: MCPServer) -> None:
        """Close a stdio server process."""
        if server._process:
            # Cancel reader task
            if server._read_task:
                server._read_task.cancel()
                try:
                    await server._read_task
                except asyncio.CancelledError:
                    pass

            # Terminate process
            try:
                server._process.terminate()
                await asyncio.wait_for(server._process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                logger.warning(f"Force killing stdio server: {server.name}")
                server._process.kill()
            except Exception as e:
                logger.error(f"Error closing stdio server: {e}")

            server._process = None
            logger.info(f"Closed stdio MCP server: {server.name}")

"""
MCP (Model Context Protocol) Client.

Provides integration with MCP servers for unified tool and resource access.
"""

import asyncio
import json
from typing import Any, Dict, List, Optional

from agent_framework.mcp.types import MCPTool, MCPResource, MCPPrompt, MCPResult


class MCPClient:
    """
    MCP client for tool and resource integration.

    Connects to MCP servers via stdio or SSE transport and provides
    unified access to tools, resources, and prompts.
    """

    def __init__(self):
        """Initialize MCP client."""
        self._servers: Dict[str, Any] = {}
        self._sessions: Dict[str, Any] = {}
        self._tools_cache: Dict[str, List[MCPTool]] = {}
        self._resources_cache: Dict[str, List[MCPResource]] = {}
        self._initialized = False

    async def connect_server(
        self,
        server_id: str,
        server_command: str,
        server_args: Optional[List[str]] = None,
        env: Optional[Dict[str, str]] = None,
    ) -> None:
        """
        Connect to MCP server via stdio transport.

        Args:
            server_id: Unique server identifier
            server_command: Server executable command
            server_args: Optional command arguments
            env: Optional environment variables

        Raises:
            ImportError: If mcp package is not installed
        """
        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError:
            raise ImportError(
                "MCP package is required. Install with: pip install mcp"
            )

        # Create server parameters
        params = StdioServerParameters(
            command=server_command,
            args=server_args or [],
            env=env,
        )

        # Store server configuration
        self._servers[server_id] = {
            "params": params,
            "stdio_client": stdio_client,
        }

    async def connect_sse_server(
        self,
        server_id: str,
        server_url: str,
    ) -> None:
        """
        Connect to MCP server via SSE transport.

        Args:
            server_id: Unique server identifier
            server_url: Server SSE URL
        """
        try:
            from mcp import ClientSession
            from mcp.client.sse import sse_client
        except ImportError:
            raise ImportError(
                "MCP package is required. Install with: pip install mcp"
            )

        self._servers[server_id] = {
            "url": server_url,
            "sse_client": sse_client,
        }

    async def initialize(self) -> None:
        """Initialize all connected servers."""
        for server_id, server_config in self._servers.items():
            await self._initialize_server(server_id)
        self._initialized = True

    async def _initialize_server(self, server_id: str) -> None:
        """Initialize a single server."""
        server_config = self._servers[server_id]

        if "params" in server_config:
            # Stdio transport
            stdio_client = server_config["stdio_client"]
            async with stdio_client(server_config["params"]) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    self._sessions[server_id] = session

                    # Cache tools and resources
                    await self._cache_server_data(server_id, session)

        elif "url" in server_config:
            # SSE transport
            sse_client = server_config["sse_client"]
            async with sse_client(server_config["url"]) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    self._sessions[server_id] = session

                    # Cache tools and resources
                    await self._cache_server_data(server_id, session)

    async def _cache_server_data(
        self,
        server_id: str,
        session: Any,
    ) -> None:
        """Cache tools and resources from a server."""
        try:
            # List tools
            tools_response = await session.list_tools()
            self._tools_cache[server_id] = [
                MCPTool(
                    name=tool.name,
                    description=tool.description,
                    input_schema=tool.inputSchema,
                )
                for tool in tools_response.tools
            ]

            # List resources
            resources_response = await session.list_resources()
            self._resources_cache[server_id] = [
                MCPResource(
                    uri=resource.uri,
                    name=resource.name,
                    description=resource.description,
                    mime_type=resource.mimeType,
                )
                for resource in resources_response.resources
            ]
        except Exception:
            # Cache may be empty if server doesn't support these methods
            self._tools_cache[server_id] = []
            self._resources_cache[server_id] = []

    async def list_tools(self) -> List[MCPTool]:
        """
        List available tools from all connected servers.

        Returns:
            List of available tools
        """
        if not self._initialized:
            await self.initialize()

        all_tools = []
        for tools in self._tools_cache.values():
            all_tools.extend(tools)
        return all_tools

    async def list_tools_by_server(self, server_id: str) -> List[MCPTool]:
        """
        List tools from a specific server.

        Args:
            server_id: Server identifier

        Returns:
            List of tools from the server
        """
        if not self._initialized:
            await self.initialize()

        return self._tools_cache.get(server_id, [])

    async def call_tool(
        self,
        tool_name: str,
        params: Dict[str, Any],
        server_id: Optional[str] = None,
    ) -> MCPResult:
        """
        Call MCP tool.

        Args:
            tool_name: Tool name
            params: Tool parameters
            server_id: Optional server ID (required if tool name is not unique)

        Returns:
            Tool execution result
        """
        if not self._initialized:
            await self.initialize()

        # Find the tool
        target_server = server_id
        if not target_server:
            # Search all servers
            for sid, tools in self._tools_cache.items():
                if any(t.name == tool_name for t in tools):
                    target_server = sid
                    break

        if not target_server:
            return MCPResult(
                success=False,
                error=f"Tool not found: {tool_name}",
            )

        session = self._sessions.get(target_server)
        if not session:
            return MCPResult(
                success=False,
                error=f"Server not connected: {target_server}",
            )

        try:
            result = await session.call_tool(tool_name, params)
            return MCPResult(
                success=True,
                content=result.content,
                metadata={"server_id": target_server},
            )
        except Exception as e:
            return MCPResult(
                success=False,
                error=str(e),
                metadata={"server_id": target_server},
            )

    async def list_resources(self) -> List[MCPResource]:
        """
        List available resources from all servers.

        Returns:
            List of available resources
        """
        if not self._initialized:
            await self.initialize()

        all_resources = []
        for resources in self._resources_cache.values():
            all_resources.extend(resources)
        return all_resources

    async def list_resources_by_server(self, server_id: str) -> List[MCPResource]:
        """
        List resources from a specific server.

        Args:
            server_id: Server identifier

        Returns:
            List of resources from the server
        """
        if not self._initialized:
            await self.initialize()

        return self._resources_cache.get(server_id, [])

    async def read_resource(self, uri: str) -> MCPResult:
        """
        Read resource by URI.

        Args:
            uri: Resource URI

        Returns:
            Resource content
        """
        if not self._initialized:
            await self.initialize()

        # Find which server has this resource
        target_server = None
        for server_id, resources in self._resources_cache.items():
            if any(r.uri == uri for r in resources):
                target_server = server_id
                break

        if not target_server:
            return MCPResult(
                success=False,
                error=f"Resource not found: {uri}",
            )

        session = self._sessions.get(target_server)
        if not session:
            return MCPResult(
                success=False,
                error=f"Server not connected: {target_server}",
            )

        try:
            result = await session.read_resource(uri)
            return MCPResult(
                success=True,
                content=result.contents,
                metadata={"server_id": target_server},
            )
        except Exception as e:
            return MCPResult(
                success=False,
                error=str(e),
                metadata={"server_id": target_server},
            )

    async def list_prompts(self) -> List[MCPPrompt]:
        """
        List available prompts from all servers.

        Returns:
            List of available prompts
        """
        if not self._initialized:
            await self.initialize()

        all_prompts = []
        for server_id, session in self._sessions.items():
            try:
                prompts_response = await session.list_prompts()
                for prompt in prompts_response.prompts:
                    all_prompts.append(
                        MCPPrompt(
                            name=prompt.name,
                            description=prompt.description,
                            arguments=[
                                {"name": arg.name, "description": arg.description}
                                for arg in prompt.arguments
                            ],
                        )
                    )
            except Exception:
                # Server may not support prompts
                continue

        return all_prompts

    async def get_prompt(
        self,
        prompt_name: str,
        arguments: Optional[Dict[str, str]] = None,
    ) -> MCPResult:
        """
        Get prompt by name.

        Args:
            prompt_name: Prompt name
            arguments: Optional prompt arguments

        Returns:
            Prompt content
        """
        if not self._initialized:
            await self.initialize()

        # Find which server has this prompt
        for server_id, session in self._sessions.items():
            try:
                result = await session.get_prompt(prompt_name, arguments or {})
                return MCPResult(
                    success=True,
                    content=result.messages,
                    metadata={"server_id": server_id},
                )
            except Exception:
                continue

        return MCPResult(
            success=False,
            error=f"Prompt not found: {prompt_name}",
        )

    async def disconnect(self, server_id: Optional[str] = None) -> None:
        """
        Disconnect from MCP servers.

        Args:
            server_id: Optional server ID to disconnect (all if not specified)
        """
        if server_id:
            if server_id in self._sessions:
                del self._sessions[server_id]
            if server_id in self._tools_cache:
                del self._tools_cache[server_id]
            if server_id in self._resources_cache:
                del self._resources_cache[server_id]
            if server_id in self._servers:
                del self._servers[server_id]
        else:
            self._sessions.clear()
            self._tools_cache.clear()
            self._resources_cache.clear()
            self._servers.clear()
            self._initialized = False

    async def close(self) -> None:
        """Close all connections."""
        await self.disconnect()

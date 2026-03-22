"""
MCP Integration Example.

Demonstrates how to integrate with MCP servers.
"""

import asyncio
import os

from agent_framework import Agent, MCPClient


async def main():
    """Run MCP integration example."""
    # Create MCP client
    mcp_client = MCPClient()

    # Connect to an MCP server (example: filesystem server)
    # In production, replace with actual MCP server
    await mcp_client.connect_server(
        server_id="example-server",
        server_command="npx",
        server_args=["-y", "@modelcontextprotocol/server-filesystem", "/tmp"],
    )

    # Initialize connection
    await mcp_client.initialize()

    # List available tools
    tools = await mcp_client.list_tools()
    print(f"Available MCP tools: {[t.name for t in tools]}")

    # List available resources
    resources = await mcp_client.list_resources()
    print(f"Available MCP resources: {[r.name for r in resources]}")

    # Create agent with MCP integration
    agent = Agent(
        local_model="qwen3:7b",
        cloud_model="gpt-4o",
        openai_api_key=os.getenv("OPENAI_API_KEY"),
    )

    # MCP tools are automatically available through mcp_client
    # The agent will query MCP when a tool is not found locally

    try:
        # Run a query that might use MCP tools
        result = await agent.run("List files in /tmp directory")
        print(f"Result: {result}")
    finally:
        await agent.close()
        await mcp_client.close()


if __name__ == "__main__":
    asyncio.run(main())

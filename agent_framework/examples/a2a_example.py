"""
A2A Agent Communication Example.

Demonstrates agent-to-agent communication using the A2A protocol.
"""

import asyncio

from agent_framework import Agent, A2AClient, A2AServer
from agent_framework.a2a.types import AgentCapability
from agent_framework.skills.builtin import CalculatorSkill


async def weather_agent_server():
    """Run a weather agent server."""
    from agent_framework.skills.builtin import WeatherSkill

    # Create agent
    agent = Agent(local_model="qwen3:7b", cloud_model="gpt-4o")
    agent.register_tool(WeatherSkill())

    # Create A2A server
    server = A2AServer(
        agent_id="weather-agent",
        agent_name="Weather Agent",
        host="localhost",
        port=8081,
    )

    # Register capability
    capability = AgentCapability(
        name="get_weather",
        description="Get weather information for a location",
        input_schema={
            "type": "object",
            "properties": {
                "location": {"type": "string"},
                "days": {"type": "integer"},
            },
            "required": ["location"],
        },
    )

    async def handle_weather(location: str, days: int = 1):
        result = await agent.run(f"What's the weather in {location} for {days} days?")
        return {"result": result}

    server.register_capability(capability, handle_weather)

    print("Weather Agent Server starting on http://localhost:8081")
    # Note: In production, run this as a background task
    # await server.run()


async def client_delegate_task():
    """Delegate a task to a remote agent."""
    # Create A2A client
    client = A2AClient(base_url="http://localhost:8081")

    try:
        # Discover capabilities
        capabilities = await client.discover_capabilities()
        print(f"Available capabilities: {[c.name for c in capabilities]}")

        # Delegate task
        response = await client.delegate_task(
            task="get_weather",
            params={"location": "Beijing", "days": 3},
        )

        if response.error:
            print(f"Error: {response.error}")
        else:
            print(f"Result: {response.result}")

    finally:
        await client.close()


async def main():
    """Run A2A example."""
    print("=== A2A Protocol Example ===")
    print("\n1. Start weather agent server (run in separate process):")
    print("   python examples/a2a_example.py server")
    print("\n2. Run client delegation:")
    print("   python examples/a2a_example.py client")


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        if sys.argv[1] == "server":
            asyncio.run(weather_agent_server())
        elif sys.argv[1] == "client":
            asyncio.run(client_delegate_task())
    else:
        asyncio.run(main())

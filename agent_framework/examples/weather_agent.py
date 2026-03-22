"""
Weather Agent Example.

Demonstrates how to use the weather skill.
"""

import asyncio
import os

from agent_framework import Agent
from agent_framework.skills.builtin import WeatherSkill


async def main():
    """Run weather agent example."""
    # Create agent
    agent = Agent(
        local_model="qwen3:7b",
        cloud_model="gpt-4o",
        openai_api_key=os.getenv("OPENAI_API_KEY"),
    )

    # Register weather skill
    weather_skill = WeatherSkill(api_key=os.getenv("OPENWEATHER_API_KEY"))
    agent.register_tool(weather_skill)

    try:
        # Get weather for Beijing
        result = await agent.run("What's the weather in Beijing?")
        print(f"Weather Result: {result}")

        # Get weather forecast
        result = await agent.run("Give me a 5-day forecast for Tokyo")
        print(f"Forecast Result: {result}")

    finally:
        await agent.close()


if __name__ == "__main__":
    asyncio.run(main())

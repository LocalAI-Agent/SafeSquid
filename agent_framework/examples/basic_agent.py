"""
Basic Agent Example.

Demonstrates how to create and run a simple agent.
"""

import asyncio
import os

from agent_framework import Agent
from agent_framework.skills.builtin import get_builtin_skills


async def main():
    """Run basic agent example."""
    # Create agent
    agent = Agent(
        local_model="qwen3:7b",
        cloud_model="gpt-4o",
        memory="redis://localhost:6379",
        vector_store="http://localhost:19530",
        openai_api_key=os.getenv("OPENAI_API_KEY"),
    )

    # Register built-in skills
    skills = get_builtin_skills()
    agent.register_tools(skills)

    try:
        # Run a simple query
        result = await agent.run("What is 25 + 17?")
        print(f"Result: {result}")

        # Run with session for memory
        session_id = "example-session"
        result = await agent.run(
            "Remember that my name is Alice",
            session_id=session_id,
        )
        print(f"Result: {result}")

        # Query memory
        result = await agent.run(
            "What is my name?",
            session_id=session_id,
        )
        print(f"Result: {result}")

    finally:
        await agent.close()


if __name__ == "__main__":
    asyncio.run(main())

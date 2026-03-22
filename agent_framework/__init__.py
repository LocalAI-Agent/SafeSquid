"""
SafeSquid Agent Framework

A secure, modular agent framework for building AI agents with
local privacy protection and cloud-based reasoning.
"""

from agent_framework.agent.core import Agent, AgentState
from agent_framework.agent.tools import Tool, ToolRegistry, ToolDefinition, ToolResult
from agent_framework.agent.memory import HybridMemory, ShortTermMemory, LongTermMemory
from agent_framework.local.safety import LocalSafetyProcessor, SafetyScanResult, PIIData
from agent_framework.local.sensitive_executor import SensitiveToolExecutor, SensitiveToolType
from agent_framework.a2a.client import A2AClient
from agent_framework.a2a.server import A2AServer
from agent_framework.mcp.client import MCPClient
from agent_framework.skills.base import Skill, SkillCategory

__version__ = "0.1.0"
__all__ = [
    # Agent
    "Agent",
    "AgentState",
    # Tools
    "Tool",
    "ToolRegistry",
    "ToolDefinition",
    "ToolResult",
    # Memory
    "HybridMemory",
    "ShortTermMemory",
    "LongTermMemory",
    # Safety
    "LocalSafetyProcessor",
    "SafetyScanResult",
    "PIIData",
    "SensitiveToolExecutor",
    "SensitiveToolType",
    # A2A
    "A2AClient",
    "A2AServer",
    # MCP
    "MCPClient",
    # Skills
    "Skill",
    "SkillCategory",
]

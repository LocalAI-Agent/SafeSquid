"""
SafeSquid Agent - Core Reasoning Engine

LangGraph-based ReAct agent loop with memory and tool execution.
Supports session-aware subagent pool with specialization.
"""

from .loop import AgentLoop
from .loop_streaming import StreamingAgentLoop
from .context import ContextBuilder
from .memory import MemoryManager, SessionContext
from .skills import SkillsLoader
from .subagent import (
    Subagent,
    SubagentConfig,
    SubagentTask,
    SubagentState,
    TaskPriority,
    SubagentSpecialization,
    SpecializationConfig,
    SubagentPool,
    SessionAwareSubagentPool,
    TaskCache,
    get_subagent_pool,
    get_session_aware_pool,
    execute_background_task,
)
from .orchestrator import (
    TaskOrchestrator,
    TaskGraph,
    OrchestratedTask,
    OrchestratorState,
)

__all__ = [
    # Core
    "AgentLoop",
    "StreamingAgentLoop",
    "ContextBuilder",
    "MemoryManager",
    "SessionContext",
    "SkillsLoader",
    # Subagents
    "Subagent",
    "SubagentConfig",
    "SubagentTask",
    "SubagentState",
    "TaskPriority",
    "SubagentSpecialization",
    "SpecializationConfig",
    "SubagentPool",
    "SessionAwareSubagentPool",
    "TaskCache",
    "get_subagent_pool",
    "get_session_aware_pool",
    "execute_background_task",
    # Orchestrator
    "TaskOrchestrator",
    "TaskGraph",
    "OrchestratedTask",
    "OrchestratorState",
]

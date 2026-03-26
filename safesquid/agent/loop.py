"""
Agent Loop

LangGraph-based ReAct loop for agent reasoning and tool execution.
Integrated with session-aware subagent system and task orchestrator.
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field

from langgraph.graph import StateGraph, END

from .memory import MemoryManager, SessionContext
from .orchestrator import TaskOrchestrator, OrchestratedTask
from .subagent import (
    SessionAwareSubagentPool,
    SubagentTask,
    TaskPriority,
    SubagentSpecialization,
)


logger = logging.getLogger(__name__)


@dataclass
class AgentState:
    """State for the agent loop."""
    messages: List[Dict[str, Any]] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    tool_results: List[Dict[str, Any]] = field(default_factory=list)
    response: Optional[str] = None
    session_context: Optional[SessionContext] = None
    orchestrated_task: Optional[OrchestratedTask] = None


class AgentLoop:
    """
    ReAct agent loop using LangGraph.
    
    Enhanced with:
    - Session-aware context loading
    - Task orchestrator integration for complex tasks
    - Subagent delegation for background tasks

    Flow:
    1. Receive sanitized input
    2. Load session context from memory
    3. LLM generates reasoning and action
    4. Execute tools (via processor) or delegate to subagents
    5. Return response
    """

    def __init__(self,
                 llm_provider: Callable,
                 memory_manager: Optional[MemoryManager] = None,
                 tool_executor: Any = None,
                 subagent_pool: Optional[SessionAwareSubagentPool] = None,
                 task_orchestrator: Optional[TaskOrchestrator] = None,
                 max_iterations: int = 10):
        """
        Initialize the agent loop.

        Args:
            llm_provider: Function to call LLM (from providers)
            memory_manager: Memory manager instance
            tool_executor: Tool executor instance
            subagent_pool: Session-aware subagent pool
            task_orchestrator: Task orchestrator for complex tasks
            max_iterations: Maximum ReAct iterations
        """
        self.llm_provider = llm_provider
        self.memory_manager = memory_manager
        self.tool_executor = tool_executor
        self.subagent_pool = subagent_pool
        self.task_orchestrator = task_orchestrator
        self.max_iterations = max_iterations

        self._graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state machine."""
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("load_context", self._load_context_step)
        workflow.add_node("reason", self._reason_step)
        workflow.add_node("execute_tools", self._execute_tools_step)
        workflow.add_node("delegate_subagent", self._delegate_subagent_step)

        # Set entry point
        workflow.set_entry_point("load_context")

        # Add edges
        workflow.add_edge("load_context", "reason")
        workflow.add_conditional_edges(
            "reason",
            self._should_continue,
            {
                "continue": "execute_tools",
                "delegate": "delegate_subagent",
                "end": END,
            }
        )
        workflow.add_edge("execute_tools", "reason")
        workflow.add_edge("delegate_subagent", "reason")

        return workflow.compile()

    def _should_continue(self, state: AgentState) -> str:
        """Determine if we should continue, delegate, or end."""
        if state.response:
            return "end"
        if len(state.tool_calls) >= self.max_iterations:
            logger.warning(f"Max iterations ({self.max_iterations}) reached")
            return "end"
        if state.tool_calls:
            # Check if any tool call is a subagent delegation
            for tool_call in state.tool_calls:
                if tool_call.get("tool_name") == "delegate_to_subagent":
                    return "delegate"
            return "continue"
        return "end"

    async def _load_context_step(self, state: AgentState) -> Dict[str, Any]:
        """Load session context from memory."""
        session_id = state.context.get("session_id")
        session_context = None
        
        if self.memory_manager and session_id:
            session_context = self.memory_manager.get_session_context(
                session_id,
                include_linked=True,
            )
        
        return {"session_context": session_context}

    async def _reason_step(self, state: AgentState) -> Dict[str, Any]:
        """
        Reasoning step - call LLM to generate next action.

        Returns:
            Updated state with tool_calls or response
        """
        # Build prompt with session context
        prompt = self._build_prompt(state)

        # Call LLM
        try:
            response = await self.llm_provider(prompt)
            return self._parse_llm_response(response, state)
        except Exception as e:
            logger.error(f"LLM error: {e}")
            return {"response": f"Error: {e}"}

    def _build_prompt(self, state: AgentState) -> str:
        """Build the prompt for the LLM using session context."""
        # Use session context if available
        session_context = state.session_context
        context_str = ""
        
        if session_context:
            context_str = session_context.to_prompt_context()
        elif self.memory_manager:
            session_id = state.context.get("session_id")
            if session_id:
                context_str = self.memory_manager.get_context(session_id)

        # Build messages
        messages = state.messages.copy()

        # Add system prompt with subagent capability
        system_prompt = """You are a helpful AI assistant with access to specialized subagents.

You can use tools to help users. When you need to use a tool, respond with:
Thought: <your reasoning>
Action: <tool_name>
Action Input: <tool_input>

For complex background tasks, you can delegate to subagents:
Action: delegate_to_subagent
Action Input: {"task_type": "research|writing|coding|analysis", "description": "...", "input_data": {...}}

When you have the final answer, respond with:
Thought: I have the answer
Final Answer: <your response>

Available tools:
"""

        if self.tool_executor:
            for tool_name in self.tool_executor.get_tools():
                system_prompt += f"- {tool_name}\n"
        
        system_prompt += "\nSpecialized subagents available:\n"
        system_prompt += "- delegate_to_subagent: Delegate complex tasks to specialized subagents\n"
        system_prompt += "  Task types: research, writing, coding, analysis, general\n"

        # Add context
        if context_str:
            system_prompt += f"\nCurrent Session Context:\n{context_str}\n"

        return system_prompt + "\n".join([m["content"] for m in messages])

    def _parse_llm_response(self, response: str, state: AgentState) -> Dict[str, Any]:
        """Parse LLM response to extract tool calls or final answer."""
        lines = response.strip().split("\n")

        # Check for final answer
        for line in lines:
            if line.startswith("Final Answer:"):
                return {"response": line.replace("Final Answer:", "").strip()}

        # Check for tool call
        tool_call = None
        action_line = None
        input_line = None

        for i, line in enumerate(lines):
            if line.startswith("Action:"):
                action_line = line.replace("Action:", "").strip()
            if line.startswith("Action Input:"):
                input_line = line.replace("Action Input:", "").strip()

        if action_line and input_line:
            tool_call = {
                "tool_name": action_line,
                "arguments": self._parse_arguments(input_line),
            }
            return {"tool_calls": state.tool_calls + [tool_call]}

        # If no clear pattern, treat as response
        return {"response": response.strip()}

    def _parse_arguments(self, input_str: str) -> Dict[str, Any]:
        """Parse tool input arguments."""
        try:
            import json
            return json.loads(input_str)
        except:
            return {"query": input_str}

    async def _execute_tools_step(self, state: AgentState) -> Dict[str, Any]:
        """Execute pending tool calls."""
        if not state.tool_calls:
            return {}

        results = []
        for tool_call in state.tool_calls:
            tool_name = tool_call.get("tool_name")
            
            # Skip subagent delegation (handled separately)
            if tool_name == "delegate_to_subagent":
                continue
            
            if self.tool_executor:
                result = await self.tool_executor.execute(
                    tool_name,
                    **tool_call.get("arguments", {})
                )
                results.append({
                    "tool_name": tool_name,
                    "result": result.data if result.success else None,
                    "error": result.error if not result.success else None,
                })
            else:
                results.append({
                    "tool_name": tool_name,
                    "error": "Tool executor not available",
                })

        # Add tool results to messages
        tool_message = {
            "role": "tool",
            "content": str(results),
        }

        return {
            "tool_results": state.tool_results + results,
            "messages": state.messages + [tool_message],
            "tool_calls": [],
        }

    async def _delegate_subagent_step(self, state: AgentState) -> Dict[str, Any]:
        """Delegate task to subagent."""
        session_id = state.context.get("session_id")
        if not session_id:
            return {"response": "Error: No session ID for subagent delegation"}
        
        # Find subagent delegation request
        delegation = None
        for tool_call in state.tool_calls:
            if tool_call.get("tool_name") == "delegate_to_subagent":
                delegation = tool_call
                break
        
        if not delegation:
            return {}
        
        args = delegation.get("arguments", {})
        task_type = args.get("task_type", "general")
        description = args.get("description", "")
        input_data = args.get("input_data", {})
        
        try:
            if self.task_orchestrator:
                # Use orchestrator for complex tasks
                orchestrated_task = await self.task_orchestrator.decompose_task(
                    session_id=session_id,
                    goal=description,
                    task_type=task_type,
                    metadata=input_data,
                )
                result = await self.task_orchestrator.execute_and_aggregate(
                    orchestrated_task,
                    timeout=300,
                )
            elif self.subagent_pool:
                # Use subagent pool directly
                result = await self.subagent_pool.execute_task(
                    session_id=session_id,
                    task_type=task_type,
                    name=description,
                    input_data=input_data,
                    timeout=300,
                )
            else:
                result = {"error": "No subagent pool or orchestrator available"}
            
            return {
                "orchestrated_task": orchestrated_task if self.task_orchestrator else None,
                "messages": state.messages + [{
                    "role": "tool",
                    "content": f"Subagent completed task: {str(result)}",
                }],
                "tool_calls": [],
            }
            
        except Exception as e:
            logger.error(f"Subagent delegation failed: {e}")
            return {
                "messages": state.messages + [{
                    "role": "tool",
                    "content": f"Subagent delegation failed: {str(e)}",
                }],
                "tool_calls": [],
            }

    async def run(self,
                  user_input: str,
                  session_id: str,
                  context: Optional[Dict[str, Any]] = None,
                  task_type: str = "general") -> str:
        """
        Run the agent loop.

        Args:
            user_input: User's input (already sanitized)
            session_id: Session identifier
            context: Additional context
            task_type: Type of task for subagent specialization

        Returns:
            Agent's response
        """
        # Initialize state with session context
        initial_state = AgentState(
            messages=[{"role": "user", "content": user_input}],
            context={
                "session_id": session_id,
                "task_type": task_type,
                **(context or {}),
            },
        )

        # Run graph
        final_state = await self._graph.ainvoke(initial_state)

        # Save to memory
        if self.memory_manager:
            response = final_state.get("response", "")
            
            # Update task state in memory
            task_state = {
                "task_type": task_type,
                "last_input": user_input,
                "last_response": response,
            }
            self.memory_manager.update_task_state(session_id, task_state)
            
            # Add interaction to history
            self.memory_manager.add_interaction(
                session_id=session_id,
                user_input=user_input,
                response=response,
            )

        return final_state.get("response", "No response generated")

    async def run_with_orchestration(
        self,
        user_input: str,
        session_id: str,
        goal: str,
        task_type: str = "general",
        timeout: Optional[float] = None,
    ) -> str:
        """
        Run the agent with task orchestration for complex goals.
        
        Args:
            user_input: User's input
            session_id: Session identifier
            goal: High-level goal to achieve
            task_type: Task type for specialization
            timeout: Optional timeout in seconds
            
        Returns:
            Agent's response with orchestrated results
        """
        if not self.task_orchestrator:
            return self.run(user_input, session_id, task_type=task_type)
        
        # Decompose and execute orchestrated task
        orchestrated_task = await self.task_orchestrator.decompose_task(
            session_id=session_id,
            goal=goal,
            task_type=task_type,
        )
        
        results = await self.task_orchestrator.execute_and_aggregate(
            orchestrated_task,
            timeout=timeout,
        )
        
        # Generate response based on results
        response = f"Completed task: {goal}\n\nResults:\n"
        for task_id, result in results.items():
            response += f"- {task_id}: {result}\n"
        
        # Save to memory
        if self.memory_manager:
            task_state = {
                "task_type": task_type,
                "goal": goal,
                "orchestrated_task_id": orchestrated_task.task_id,
                "progress": orchestrated_task.progress,
                "results": results,
            }
            self.memory_manager.update_task_state(session_id, task_state)
            self.memory_manager.add_interaction(
                session_id=session_id,
                user_input=user_input,
                response=response,
            )
        
        return response

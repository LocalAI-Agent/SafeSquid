"""
Agent Loop

LangGraph-based ReAct loop for agent reasoning and tool execution.
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field

from langgraph.graph import StateGraph, END


logger = logging.getLogger(__name__)


@dataclass
class AgentState:
    """State for the agent loop."""
    messages: List[Dict[str, Any]] = field(default_factory=list)
    context: Dict[str, Any] = field(default_factory=dict)
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    tool_results: List[Dict[str, Any]] = field(default_factory=list)
    response: Optional[str] = None


class AgentLoop:
    """
    ReAct agent loop using LangGraph.
    
    Flow:
    1. Receive sanitized input
    2. Load context from memory
    3. LLM generates reasoning and action
    4. Execute tools (via processor)
    5. Return response
    """
    
    def __init__(self, 
                 llm_provider: Callable,
                 memory_manager: Any = None,
                 tool_executor: Any = None,
                 max_iterations: int = 10):
        """
        Initialize the agent loop.
        
        Args:
            llm_provider: Function to call LLM (from providers)
            memory_manager: Memory manager instance
            tool_executor: Tool executor instance
            max_iterations: Maximum ReAct iterations
        """
        self.llm_provider = llm_provider
        self.memory_manager = memory_manager
        self.tool_executor = tool_executor
        self.max_iterations = max_iterations
        
        self._graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the LangGraph state machine."""
        workflow = StateGraph(AgentState)
        
        # Add nodes
        workflow.add_node("reason", self._reason_step)
        workflow.add_node("execute_tools", self._execute_tools_step)
        
        # Set entry point
        workflow.set_entry_point("reason")
        
        # Add edges
        workflow.add_conditional_edges(
            "reason",
            self._should_continue,
            {
                "continue": "execute_tools",
                "end": END,
            }
        )
        workflow.add_edge("execute_tools", "reason")
        
        return workflow.compile()
    
    def _should_continue(self, state: AgentState) -> str:
        """Determine if we should continue or end."""
        if state.response:
            return "end"
        if len(state.tool_calls) >= self.max_iterations:
            logger.warning(f"Max iterations ({self.max_iterations}) reached")
            return "end"
        if state.tool_calls:
            return "continue"
        return "end"
    
    async def _reason_step(self, state: AgentState) -> Dict[str, Any]:
        """
        Reasoning step - call LLM to generate next action.
        
        Returns:
            Updated state with tool_calls or response
        """
        # Build prompt with context
        prompt = self._build_prompt(state)
        
        # Call LLM
        try:
            response = await self.llm_provider(prompt)
            return self._parse_llm_response(response, state)
        except Exception as e:
            logger.error(f"LLM error: {e}")
            return {"response": f"Error: {e}"}
    
    def _build_prompt(self, state: AgentState) -> str:
        """Build the prompt for the LLM."""
        # Get context from memory
        context = ""
        if self.memory_manager:
            session_id = state.context.get("session_id")
            if session_id:
                context = self.memory_manager.get_context(session_id)
        
        # Build messages
        messages = state.messages.copy()
        
        # Add system prompt
        system_prompt = """You are a helpful AI assistant.

You can use tools to help users. When you need to use a tool, respond with:
Thought: <your reasoning>
Action: <tool_name>
Action Input: <tool_input>

When you have the final answer, respond with:
Thought: I have the answer
Final Answer: <your response>

Available tools:
"""
        
        if self.tool_executor:
            for tool_name in self.tool_executor.get_tools():
                system_prompt += f"- {tool_name}\n"
        
        # Add context
        if context:
            system_prompt += f"\nContext:\n{context}\n"
        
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
        # Simple JSON-like parsing (improve with proper parser)
        try:
            import json
            return json.loads(input_str)
        except:
            # Fallback: treat as single argument
            return {"query": input_str}
    
    async def _execute_tools_step(self, state: AgentState) -> Dict[str, Any]:
        """Execute pending tool calls."""
        if not state.tool_calls:
            return {}
        
        results = []
        for tool_call in state.tool_calls:
            if self.tool_executor:
                result = await self.tool_executor.execute(
                    tool_call["tool_name"],
                    **tool_call.get("arguments", {})
                )
                results.append({
                    "tool_name": tool_call["tool_name"],
                    "result": result.data if result.success else None,
                    "error": result.error if not result.success else None,
                })
            else:
                results.append({
                    "tool_name": tool_call["tool_name"],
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
            "tool_calls": [],  # Clear tool calls
        }
    
    async def run(self, 
                  user_input: str,
                  session_id: str,
                  context: Optional[Dict[str, Any]] = None) -> str:
        """
        Run the agent loop.
        
        Args:
            user_input: User's input (already sanitized)
            session_id: Session identifier
            context: Additional context
            
        Returns:
            Agent's response
        """
        # Initialize state
        initial_state = AgentState(
            messages=[{"role": "user", "content": user_input}],
            context={"session_id": session_id, **(context or {})},
        )
        
        # Run graph
        final_state = await self._graph.ainvoke(initial_state)
        
        # Save to memory
        if self.memory_manager:
            self.memory_manager.add_interaction(
                session_id=session_id,
                user_input=user_input,
                response=final_state.get("response", ""),
            )
        
        return final_state.get("response", "No response generated")

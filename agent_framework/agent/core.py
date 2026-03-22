"""
Agent Core with ReAct Loop.

Implements the main Agent class with ReAct (Reasoning + Acting) loop
using LangGraph for state machine orchestration.
"""

import asyncio
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, AsyncIterator, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, Field

try:
    from langgraph.graph import StateGraph, END
    from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
except ImportError:
    StateGraph = None
    END = None
    HumanMessage = None
    AIMessage = None
    SystemMessage = None

from agent_framework.agent.tools import Tool, ToolRegistry, ToolResult
from agent_framework.agent.memory import HybridMemory, ShortTermMemory, LongTermMemory
from agent_framework.local.safety import LocalSafetyProcessor, SafetyScanResult
from agent_framework.local.sensitive_executor import (
    SensitiveToolExecutor,
    SensitiveToolType,
    register_builtin_handlers,
)
from agent_framework.mcp.client import MCPClient
from agent_framework.a2a.client import A2AClient


class ReActStep(str, Enum):
    """ReAct loop step enumeration."""

    THOUGHT = "thought"
    ACTION = "action"
    OBSERVATION = "observation"
    FINAL_ANSWER = "final_answer"


class Thought(BaseModel):
    """Agent thought in ReAct loop."""

    content: str = Field(..., description="Thought content")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Timestamp")


class Action(BaseModel):
    """Agent action in ReAct loop."""

    tool_name: str = Field(..., description="Tool to invoke")
    params: Dict[str, Any] = Field(default_factory=dict, description="Tool parameters")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Timestamp")


class Observation(BaseModel):
    """Observation from tool execution."""

    result: Any = Field(default=None, description="Tool execution result")
    error: Optional[str] = Field(default=None, description="Error if failed")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Timestamp")


class AgentState(BaseModel):
    """Agent state for LangGraph."""

    session_id: str = Field(..., description="Session identifier")
    input: str = Field(..., description="User input")
    thoughts: List[Thought] = Field(default_factory=list, description="Thought history")
    actions: List[Action] = Field(default_factory=list, description="Action history")
    observations: List[Observation] = Field(default_factory=list, description="Observation history")
    current_step: ReActStep = Field(default=ReActStep.THought, description="Current step")
    final_answer: Optional[str] = Field(default=None, description="Final answer")
    iteration_count: int = Field(default=0, description="Iteration counter")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    messages: List[Dict[str, Any]] = Field(default_factory=list, description="Chat messages")

    class Config:
        arbitrary_types_allowed = True


class Agent:
    """
    Main Agent class with ReAct loop.

    Provides a secure, privacy-first agent with:
    - Local safety processing for PII detection
    - ReAct reasoning loop via LangGraph
    - Hybrid memory (Redis + Vector DB)
    - Tool execution with sensitive tool handling
    - A2A protocol for agent delegation
    - MCP integration for external tools
    """

    def __init__(
        self,
        local_model: str = "qwen3:7b",
        cloud_model: str = "gpt-4o",
        memory: Optional[str] = None,
        vector_store: Optional[str] = None,
        langsmith_api_key: Optional[str] = None,
        max_iterations: int = 10,
        ollama_base_url: str = "http://localhost:11434",
        openai_api_key: Optional[str] = None,
    ):
        """
        Initialize Agent.

        Args:
            local_model: Local model for safety processing
            cloud_model: Cloud model for reasoning
            memory: Redis URL for short-term memory
            vector_store: Milvus URL for long-term memory
            langsmith_api_key: LangSmith API key for tracing
            max_iterations: Max ReAct iterations
            ollama_base_url: Ollama server base URL
            openai_api_key: OpenAI API key for cloud model
        """
        self.local_model = local_model
        self.cloud_model = cloud_model
        self.max_iterations = max_iterations
        self.ollama_base_url = ollama_base_url
        self.openai_api_key = openai_api_key

        # Initialize components
        self.safety_processor = LocalSafetyProcessor(
            model_name=local_model,
            ollama_base_url=ollama_base_url,
        )

        self.sensitive_executor = SensitiveToolExecutor(self.safety_processor)
        register_builtin_handlers(self.sensitive_executor)

        # Memory system
        self.memory: Optional[HybridMemory] = None
        if memory or vector_store:
            short_term = ShortTermMemory(redis_url=memory) if memory else None
            long_term = LongTermMemory(milvus_uri=vector_store) if vector_store else None
            self.memory = HybridMemory(
                short_term=short_term,
                long_term=long_term,
            )

        # Tool registry
        self.tool_registry = ToolRegistry()

        # MCP client
        self.mcp_client = MCPClient()

        # LangSmith tracing
        self.langsmith_api_key = langsmith_api_key
        if langsmith_api_key:
            self._setup_langsmith()

        # LangGraph state machine
        self._graph: Optional[Any] = None
        self._llm_client: Optional[Any] = None

    def _setup_langsmith(self) -> None:
        """Setup LangSmith tracing."""
        import os
        os.environ["LANGSMITH_API_KEY"] = self.langsmith_api_key
        os.environ["LANGSMITH_TRACING"] = "true"
        os.environ["LANGSMITH_PROJECT"] = "safesquid-agent"

    def _get_llm_client(self) -> Any:
        """Get LLM client for cloud reasoning."""
        if self._llm_client is None:
            try:
                from langchain_openai import ChatOpenAI
                self._llm_client = ChatOpenAI(
                    model=self.cloud_model,
                    api_key=self.openai_api_key,
                    temperature=0,
                )
            except ImportError:
                raise ImportError(
                    "langchain-openai is required for cloud reasoning. "
                    "Install with: pip install langchain-openai"
                )
        return self._llm_client

    def register_tool(self, tool: Tool) -> None:
        """
        Register a tool with the agent.

        Args:
            tool: Tool instance to register
        """
        self.tool_registry.register(tool)

    def register_tools(self, tools: List[Tool]) -> None:
        """
        Register multiple tools.

        Args:
            tools: List of tool instances
        """
        for tool in tools:
            self.tool_registry.register(tool)

    async def run(
        self,
        input: str,
        session_id: Optional[str] = None,
        stream: bool = False,
    ) -> Union[str, AsyncIterator[ReActStep]]:
        """
        Run agent with ReAct loop.

        Args:
            input: User input
            session_id: Optional session ID for memory
            stream: Whether to stream ReAct steps

        Returns:
            Final answer or async iterator of steps
        """
        # Generate session ID if not provided
        if not session_id:
            session_id = str(uuid.uuid4())

        # Build initial state
        state = AgentState(
            session_id=session_id,
            input=input,
            current_step=ReActStep.THought,
        )

        # Run safety scan
        scan_result = await self._safety_scan(input)
        state.metadata["safety_scan"] = scan_result.model_dump()

        # Get context from memory
        if self.memory:
            await self.memory.connect()
            context = await self._build_context(session_id)
            state.metadata["context"] = context

        # Build the graph if not already built
        if self._graph is None:
            self._build_graph()

        # Run the ReAct loop
        if stream:
            async for step in self._run_stream(state):
                yield step
        else:
            final_state = await self._run_complete(state)
            result = final_state.final_answer

            # Store in memory
            if self.memory:
                await self.memory.add_conversation(
                    session_id=session_id,
                    user_input=input,
                    assistant_response=result or "",
                )

            return result

    async def _safety_scan(self, text: str) -> SafetyScanResult:
        """Run local safety scan on input."""
        return await self.safety_processor.scan(text)

    async def _build_context(self, session_id: str) -> str:
        """Build context from memory."""
        if not self.memory:
            return ""

        messages = await self.memory.get_context(session_id)
        if not messages:
            return ""

        context_parts = []
        for msg in messages[-10:]:  # Last 10 messages
            context_parts.append(f"{msg.role}: {msg.content}")

        return "\n".join(context_parts)

    def _build_graph(self) -> None:
        """Build LangGraph state machine."""
        if StateGraph is None:
            raise ImportError(
                "langgraph is required. Install with: pip install langgraph"
            )

        # Define the graph
        workflow = StateGraph(AgentState)

        # Add nodes
        workflow.add_node("thought", self._thought_node)
        workflow.add_node("action", self._action_node)
        workflow.add_node("observation", self._observation_node)
        workflow.add_node("final_answer", self._final_answer_node)

        # Set entry point
        workflow.set_entry_point("thought")

        # Add edges
        workflow.add_conditional_edges(
            "thought",
            self._should_continue,
            {
                "continue": "action",
                "end": "final_answer",
            },
        )

        workflow.add_edge("action", "observation")
        workflow.add_edge("observation", "thought")
        workflow.add_edge("final_answer", END)

        self._graph = workflow.compile()

    def _should_continue(self, state: AgentState) -> Literal["continue", "end"]:
        """Determine if ReAct loop should continue."""
        if state.iteration_count >= self.max_iterations:
            return "end"
        if state.final_answer is not None:
            return "end"
        return "continue"

    async def _thought_node(self, state: AgentState) -> Dict[str, Any]:
        """Generate thought based on current state."""
        state.iteration_count += 1
        state.current_step = ReActStep.THought

        # Build prompt for thought generation
        prompt = self._build_thought_prompt(state)

        # Generate thought using LLM
        thought_content = await self._generate_thought(prompt)

        thought = Thought(content=thought_content)
        state.thoughts.append(thought)

        # Update messages
        state.messages.append({"role": "assistant", "content": f"Thought: {thought_content}"})

        return {"thoughts": state.thoughts, "messages": state.messages, "iteration_count": state.iteration_count}

    def _build_thought_prompt(self, state: AgentState) -> str:
        """Build prompt for thought generation."""
        available_tools = self.tool_registry.list_tools()
        tools_info = "\n".join([f"- {t.name}: {t.description}" for t in available_tools])

        context = state.metadata.get("context", "")
        safety_info = state.metadata.get("safety_scan", {})

        prompt = f"""You are a helpful AI assistant. Analyze the user's request and decide what to do next.

Context from previous conversation:
{context if context else "No previous context"}

Available tools:
{tools_info if tools_info else "No tools available"}

User input: {state.input}

Safety scan result: {safety_info.get('is_sensitive', False)} (risk level: {safety_info.get('risk_level', 'unknown')})

Previous thoughts and actions:
"""

        for i, (thought, action, obs) in enumerate(zip(
            state.thoughts,
            state.actions + [None] * (len(state.thoughts) - len(state.actions)),
            state.observations + [None] * (len(state.thoughts) - len(state.observations)),
        )):
            prompt += f"\n{i+1}. Thought: {thought.content}"
            if action:
                prompt += f"\n   Action: {action.tool_name}({action.params})"
            if obs:
                if obs.error:
                    prompt += f"\n   Error: {obs.error}"
                else:
                    prompt += f"\n   Result: {obs.result}"

        prompt += """
What should you do next? If you have enough information to answer, provide the final answer.
Otherwise, think step by step and decide which tool to use.

Respond in the following format:
THOUGHT: [Your reasoning]
ACTION: [tool_name] or FINAL_ANSWER

If using a tool:
PARAMS: {"param1": "value1", ...}
"""

        return prompt

    async def _generate_thought(self, prompt: str) -> str:
        """Generate thought using LLM."""
        try:
            llm = self._get_llm_client()
            response = await llm.ainvoke(prompt)
            return response.content
        except Exception as e:
            # Fallback: simple thought based on input
            return f"Processing user request: {prompt[:100]}..."

    async def _action_node(self, state: AgentState) -> Dict[str, Any]:
        """Decide action based on thought."""
        state.current_step = ReActStep.ACTION

        # Parse the last thought to determine action
        last_thought = state.thoughts[-1].content if state.thoughts else ""

        # Extract tool name and params from thought
        tool_name, params = self._parse_action(last_thought)

        if tool_name:
            action = Action(tool_name=tool_name, params=params or {})
            state.actions.append(action)
            state.messages.append({"role": "assistant", "content": f"Action: {tool_name}({params})"})
        else:
            # No tool selected, move to final answer
            state.final_answer = self._extract_final_answer(last_thought)

        return {
            "actions": state.actions,
            "final_answer": state.final_answer,
            "messages": state.messages,
            "current_step": state.current_step,
        }

    def _parse_action(self, thought: str) -> tuple[Optional[str], Optional[Dict[str, Any]]]:
        """Parse action from thought text."""
        import re

        # Look for ACTION: pattern
        action_match = re.search(r"ACTION:\s*(\w+)", thought, re.IGNORECASE)
        if not action_match:
            return None, None

        tool_name = action_match.group(1)

        # Look for PARAMS: pattern
        params_match = re.search(r"PARAMS:\s*(\{[^}]+\})", thought, re.IGNORECASE)
        if params_match:
            try:
                import json
                params = json.loads(params_match.group(1))
                return tool_name, params
            except json.JSONDecodeError:
                pass

        return tool_name, {}

    def _extract_final_answer(self, thought: str) -> str:
        """Extract final answer from thought."""
        import re

        # Look for FINAL_ANSWER: pattern
        match = re.search(r"FINAL_ANSWER:\s*(.+)", thought, re.IGNORECASE)
        if match:
            return match.group(1).strip()

        # If no explicit final answer, return the thought
        return thought

    async def _observation_node(self, state: AgentState) -> Dict[str, Any]:
        """Execute action and get observation."""
        state.current_step = ReActStep.OBSERVATION

        if not state.actions:
            return {"observations": state.observations}

        last_action = state.actions[-1]
        tool_name = last_action.tool_name
        params = last_action.params

        # Execute the tool
        result = await self._execute_tool(tool_name, params)

        observation = Observation(
            result=result.result if result.success else None,
            error=result.error if not result.success else None,
        )
        state.observations.append(observation)

        result_text = str(result.result) if result.success else f"Error: {result.error}"
        state.messages.append({"role": "user", "content": f"Observation: {result_text}"})

        return {
            "observations": state.observations,
            "messages": state.messages,
            "current_step": state.current_step,
        }

    async def _execute_tool(self, tool_name: str, params: Dict[str, Any]) -> ToolResult:
        """Execute a tool by name."""
        # Check if it's a registered tool
        tool = self.tool_registry.get(tool_name)
        if tool:
            if tool.is_sensitive:
                # Use sensitive executor
                return await self._execute_sensitive_tool(tool_name, params)
            try:
                return await tool.execute(params)
            except Exception as e:
                return ToolResult(success=False, error=str(e))

        # Check MCP tools
        mcp_tools = await self.mcp_client.list_tools()
        for mcp_tool in mcp_tools:
            if mcp_tool.name == tool_name:
                result = await self.mcp_client.call_tool(tool_name, params)
                return ToolResult(
                    success=result.success,
                    result=result.content,
                    error=result.error,
                )

        return ToolResult(success=False, error=f"Unknown tool: {tool_name}")

    async def _execute_sensitive_tool(
        self,
        tool_name: str,
        params: Dict[str, Any],
    ) -> ToolResult:
        """Execute a sensitive tool locally."""
        # Map tool name to SensitiveToolType
        type_map = {
            "send_email": SensitiveToolType.EMAIL_SEND,
            "file_read": SensitiveToolType.FILE_ACCESS,
            "file_write": SensitiveToolType.FILE_ACCESS,
            "db_write": SensitiveToolType.DATABASE_WRITE,
        }

        tool_type = type_map.get(tool_name)
        if not tool_type:
            return ToolResult(success=False, error=f"Unknown sensitive tool: {tool_name}")

        result = await self.sensitive_executor.execute(
            tool_type=tool_type,
            params=params,
            user_confirmation=True,  # In production, require explicit confirmation
        )

        return ToolResult(
            success=result.success,
            result=result.result,
            error=result.error,
        )

    async def _final_answer_node(self, state: AgentState) -> Dict[str, Any]:
        """Generate final answer."""
        state.current_step = ReActStep.FINAL_ANSWER

        if not state.final_answer:
            # Synthesize final answer from observations
            if state.observations:
                answers = [str(obs.result) for obs in state.observations if obs.result]
                state.final_answer = "\n".join(answers) if answers else "No result available"
            else:
                state.final_answer = state.input  # Echo input if no processing done

        return {"final_answer": state.final_answer, "current_step": state.current_step}

    async def _run_stream(self, state: AgentState) -> AsyncIterator[ReActStep]:
        """Run ReAct loop with streaming."""
        yield state.current_step

        while state.current_step != ReActStep.FINAL_ANSWER:
            if state.current_step == ReActStep.THought:
                await self._thought_node(state)
            elif state.current_step == ReActStep.ACTION:
                await self._action_node(state)
            elif state.current_step == ReActStep.OBSERVATION:
                await self._observation_node(state)

            yield state.current_step

            # Check termination conditions
            if state.iteration_count >= self.max_iterations:
                await self._final_answer_node(state)
                yield state.current_step
                break

        yield state.current_step

    async def _run_complete(self, state: AgentState) -> AgentState:
        """Run complete ReAct loop."""
        max_iterations = self.max_iterations

        while state.iteration_count < max_iterations:
            # Thought
            await self._thought_node(state)

            # Check if we should end
            if state.final_answer:
                break

            # Action
            await self._action_node(state)

            if state.final_answer:
                await self._final_answer_node(state)
                break

            # Observation
            await self._observation_node(state)

        # Final answer if not set
        if not state.final_answer:
            await self._final_answer_node(state)

        return state

    async def close(self) -> None:
        """Close agent resources."""
        await self.safety_processor.close()
        if self.memory:
            await self.memory.close()
        await self.mcp_client.close()

    async def __aenter__(self) -> "Agent":
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.close()

"""
Streaming Agent Loop

Gemini CLI mode streaming implementation:
- Show: Tool calls, progress, token output
- Hide: Thought reasoning process
"""

import logging
from typing import Any, AsyncIterator, Callable, Dict, List, Optional

from ..core.stream import (
    StreamEvent,
    StreamEventType,
    status_event,
    tool_call_event,
    tool_result_event,
    token_event,
    thought_event,
    observation_event,
    done_event,
    error_event,
)
from .memory import MemoryManager, SessionContext
from .orchestrator import TaskOrchestrator
from .subagent import SessionAwareSubagentPool


logger = logging.getLogger(__name__)


class StreamingAgentLoop:
    """
    Streaming agent loop with Gemini CLI mode display.
    
    Features:
    - Real-time token streaming from LLM
    - Tool call visibility (name + arguments)
    - Progress indicators for long operations
    - Hidden reasoning thoughts (internal logging only)
    """
    
    def __init__(
        self,
        llm_provider: Callable,
        memory_manager: Optional[MemoryManager] = None,
        tool_executor: Any = None,
        subagent_pool: Optional[SessionAwareSubagentPool] = None,
        task_orchestrator: Optional[TaskOrchestrator] = None,
        max_iterations: int = 10,
    ):
        """
        Initialize streaming agent loop.
        
        Args:
            llm_provider: LLM provider with chat_stream support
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
    
    async def run_stream(
        self,
        user_input: str,
        session_id: str,
        task_type: str = "general",
        context: Optional[Dict[str, Any]] = None,
    ) -> AsyncIterator[StreamEvent]:
        """
        Run streaming ReAct loop (Gemini CLI mode).
        
        Args:
            user_input: User input (sanitized)
            session_id: Session identifier
            task_type: Task type for specialization
            context: Additional context
            
        Yields:
            StreamEvent objects (visible and hidden events)
        """
        try:
            # Load session context
            yield status_event("正在思考...", session_id, visible=True)
            
            session_context = None
            if self.memory_manager:
                session_context = self.memory_manager.get_session_context(session_id)
            
            # Build initial messages
            messages = self._build_messages(user_input, session_context, context)
            
            # ReAct loop
            tool_calls_history = []
            
            for iteration in range(self.max_iterations):
                # === REASON STEP ===
                # Stream LLM response token by token
                full_response = ""
                
                yield status_event(f"正在生成回答... (第 {iteration + 1} 轮)", session_id, visible=True)
                
                try:
                    async for token in self.llm_provider.chat_stream(messages):
                        full_response += token
                        # Stream token to user (typewriter effect)
                        yield token_event(token, session_id)
                    
                except Exception as e:
                    logger.error(f"LLM streaming error: {e}")
                    yield error_event(f"LLM 错误：{str(e)}", session_id, visible=True)
                    break
                
                # Parse response
                parsed = self._parse_llm_response(full_response)
                
                # Check for final answer
                if parsed.get("response"):
                    # Complete!
                    yield done_event(session_id)
                    
                    # Save to memory
                    if self.memory_manager:
                        self._save_to_memory(
                            session_id,
                            user_input,
                            parsed["response"],
                            task_type,
                        )
                    break
                
                # === ACTION STEP ===
                if parsed.get("tool_calls"):
                    tool_call = parsed["tool_calls"][0]
                    tool_name = tool_call.get("tool_name")
                    arguments = tool_call.get("arguments", {})
                    
                    # Skip if no tool name
                    if not tool_name:
                        break
                    
                    # Handle subagent delegation specially
                    if tool_name == "delegate_to_subagent":
                        async for event in self._delegate_to_subagent_stream(
                            session_id,
                            arguments,
                        ):
                            yield event
                        # Continue loop after subagent completes
                        continue
                    
                    # Show tool call (Gemini CLI style)
                    yield tool_call_event(tool_name, arguments, session_id)
                    
                    # Show execution status
                    yield status_event(f"正在执行 {tool_name}...", session_id, visible=True)
                    
                    # Execute tool
                    try:
                        result = await self.tool_executor.execute(
                            tool_name,
                            **arguments,
                        )
                        
                        # Show tool result summary
                        result_summary = self._summarize_tool_result(tool_name, result)
                        yield tool_result_event(result_summary, session_id)
                        
                        # Log detailed observation (hidden from UI)
                        observation_event(str(result), session_id)
                        
                        # Add tool result to messages for next iteration
                        messages.append({
                            "role": "assistant",
                            "content": full_response,
                        })
                        messages.append({
                            "role": "tool",
                            "content": str(result),
                            "tool_call_id": tool_name,
                        })
                        
                    except Exception as e:
                        logger.error(f"Tool execution error: {e}")
                        yield error_event(f"工具执行失败：{str(e)}", session_id, visible=True)
                        messages.append({
                            "role": "tool",
                            "content": f"Error: {str(e)}",
                            "tool_call_id": tool_name,
                        })
                else:
                    # No tool call and no final answer - treat as response
                    yield done_event(session_id)
                    break
            
        except Exception as e:
            logger.error(f"Streaming agent loop error: {e}")
            yield error_event(f"系统错误：{str(e)}", session_id, visible=True)
    
    def _build_messages(
        self,
        user_input: str,
        session_context: Optional[SessionContext],
        additional_context: Optional[Dict[str, Any]],
    ) -> List[Dict[str, str]]:
        """Build messages for LLM with system prompt."""
        
        # System prompt for Gemini CLI mode
        system_prompt = """You are a helpful AI assistant with access to tools.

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
        
        # Add context if available
        if session_context:
            context_str = session_context.to_prompt_context()
            system_prompt += f"\nCurrent Session Context:\n{context_str}\n"
        
        # Build messages list
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ]
        
        return messages
    
    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        """Parse LLM response to extract tool calls or final answer."""
        lines = response.strip().split("\n")
        
        # Check for final answer
        for line in lines:
            if line.startswith("Final Answer:"):
                return {
                    "response": line.replace("Final Answer:", "").strip()
                }
        
        # Check for tool call
        action_line = None
        input_line = None
        
        for line in lines:
            if line.startswith("Action:"):
                action_line = line.replace("Action:", "").strip()
            if line.startswith("Action Input:"):
                input_line = line.replace("Action Input:", "").strip()
        
        if action_line and input_line:
            return {
                "tool_calls": [{
                    "tool_name": action_line,
                    "arguments": self._parse_arguments(input_line),
                }]
            }
        
        # No clear pattern - treat as response
        return {"response": response.strip()}
    
    def _parse_arguments(self, input_str: str) -> Dict[str, Any]:
        """Parse tool input arguments."""
        try:
            import json
            return json.loads(input_str)
        except:
            return {"query": input_str}
    
    def _summarize_tool_result(self, tool_name: str, result: Any) -> str:
        """Generate a brief summary of tool result for display."""
        # Gemini CLI style: brief summary
        if hasattr(result, "success") and result.success:
            return f"{tool_name} 执行成功"
        elif hasattr(result, "success"):
            return f"{tool_name} 执行失败"
        else:
            result_str = str(result)[:100]
            if len(str(result)) > 100:
                result_str += "..."
            return f"{tool_name} 完成：{result_str}"
    
    def _save_to_memory(
        self,
        session_id: str,
        user_input: str,
        response: str,
        task_type: str,
    ) -> None:
        """Save interaction to memory."""
        if self.memory_manager:
            # Update task state
            task_state = {
                "task_type": task_type,
                "last_input": user_input,
                "last_response": response,
            }
            self.memory_manager.update_task_state(session_id, task_state)
            
            # Add interaction
            self.memory_manager.add_interaction(
                session_id=session_id,
                user_input=user_input,
                response=response,
            )
    
    async def _delegate_to_subagent_stream(
        self,
        session_id: str,
        arguments: Dict[str, Any],
    ) -> AsyncIterator[StreamEvent]:
        """Delegate task to subagent with streaming."""
        task_type = arguments.get("task_type", "general")
        description = arguments.get("description", "")
        input_data = arguments.get("input_data", {})
        
        yield status_event(f"委派任务给专业代理：{task_type}...", session_id, visible=True)
        
        try:
            if self.task_orchestrator:
                # Use orchestrator
                orchestrated_task = await self.task_orchestrator.decompose_task(
                    session_id=session_id,
                    goal=description,
                    task_type=task_type,
                    metadata=input_data,
                )
                
                # Show progress
                yield status_event(
                    f"正在处理 {orchestrated_task.goal}...",
                    session_id,
                    visible=True,
                )
                
                # Execute and stream progress
                results = await self.task_orchestrator.execute_and_aggregate(
                    orchestrated_task,
                    timeout=300,
                )
                
                yield tool_result_event(
                    f"子代理任务完成：{description}",
                    session_id,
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
                
                yield tool_result_event(
                    f"子代理任务完成：{description}",
                    session_id,
                )
            else:
                yield error_event(
                    "没有可用的子代理池或协调器",
                    session_id,
                    visible=True,
                )
                
        except Exception as e:
            logger.error(f"Subagent delegation error: {e}")
            yield error_event(f"子代理任务失败：{str(e)}", session_id, visible=True)

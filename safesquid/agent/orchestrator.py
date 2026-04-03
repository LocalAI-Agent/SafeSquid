"""
Task Orchestrator

Coordinates tasks between main agent and subagents.
Handles task decomposition, assignment, progress tracking, and result aggregation.
"""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional, Callable, Set
from dataclasses import dataclass, field
from enum import Enum

from .subagent import (
    SubagentTask,
    SubagentState,
    TaskPriority,
    SessionAwareSubagentPool,
    get_session_aware_pool,
)
from .memory import MemoryManager, SessionContext


logger = logging.getLogger(__name__)


class OrchestratorState(Enum):
    """Orchestrator states."""
    IDLE = "idle"
    DECOMPOSING = "decomposing"
    EXECUTING = "executing"
    AGGREGATING = "aggregating"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class OrchestratedTask:
    """
    A high-level task that may be decomposed into subtasks.
    """
    task_id: str
    session_id: str
    goal: str
    task_type: str = "general"
    state: OrchestratorState = OrchestratorState.IDLE
    subtasks: List[str] = field(default_factory=list)  # Subtask IDs
    results: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_complete(self) -> bool:
        """Check if task is complete."""
        return self.state in (OrchestratorState.COMPLETED, OrchestratorState.FAILED)


@dataclass
class TaskDependency:
    """Represents a dependency between tasks."""
    task_id: str
    depends_on: List[str]  # List of task IDs that must complete first
    condition: Optional[str] = None  # Optional condition for dependency


class TaskGraph:
    """
    Manages task dependencies and execution order.
    
    Features:
    - Dependency tracking
    - Topological sorting for execution order
    - Parallel execution of independent tasks
    """
    
    def __init__(self):
        self._tasks: Dict[str, SubagentTask] = {}
        self._dependencies: Dict[str, TaskDependency] = {}
        self._completed: Set[str] = set()
        self._failed: Set[str] = set()
    
    def add_task(self, task: SubagentTask) -> None:
        """Add a task to the graph."""
        self._tasks[task.task_id] = task
    
    def add_dependency(
        self, 
        task_id: str, 
        depends_on: List[str],
        condition: Optional[str] = None,
    ) -> None:
        """Add dependency for a task."""
        self._dependencies[task_id] = TaskDependency(
            task_id=task_id,
            depends_on=depends_on,
            condition=condition,
        )
    
    def get_ready_tasks(self) -> List[SubagentTask]:
        """Get tasks that are ready to execute (all dependencies met)."""
        ready = []
        for task_id, task in self._tasks.items():
            if task_id in self._completed or task_id in self._failed:
                continue
            if task.state in (SubagentState.RUNNING, SubagentState.COMPLETED):
                continue
            
            # Check dependencies
            dep = self._dependencies.get(task_id)
            if dep:
                if not all(d in self._completed for d in dep.depends_on):
                    continue
            
            ready.append(task)
        
        return ready
    
    def mark_completed(self, task_id: str) -> None:
        """Mark a task as completed."""
        self._completed.add(task_id)
        if task_id in self._tasks:
            self._tasks[task_id].state = SubagentState.COMPLETED
    
    def mark_failed(self, task_id: str) -> None:
        """Mark a task as failed."""
        self._failed.add(task_id)
        if task_id in self._tasks:
            self._tasks[task_id].state = SubagentState.FAILED
    
    def get_execution_order(self) -> List[List[str]]:
        """
        Get execution order as layers of parallel tasks.
        
        Returns:
            List of lists, where each inner list contains task IDs
            that can be executed in parallel.
        """
        # Topological sort with level detection
        in_degree = {task_id: 0 for task_id in self._tasks}
        
        for dep in self._dependencies.values():
            for dep_id in dep.depends_on:
                if dep_id in in_degree:
                    in_degree[dep.task_id] = in_degree.get(dep.task_id, 0) + 1
        
        # Find all tasks with no dependencies
        layers = []
        remaining = set(self._tasks.keys())
        
        while remaining:
            # Find tasks with in_degree 0
            ready = [t for t in remaining if in_degree.get(t, 0) == 0]
            if not ready:
                # Cycle detected or all remaining have unmet dependencies
                logger.warning(f"Task graph has unmet dependencies: {remaining}")
                break
            
            layers.append(ready)
            
            # Remove completed layer and update in_degrees
            for task_id in ready:
                remaining.remove(task_id)
                for dep in self._dependencies.values():
                    if task_id in dep.depends_on:
                        in_degree[dep.task_id] -= 1
        
        return layers
    
    def get_stats(self) -> Dict[str, Any]:
        """Get graph statistics."""
        return {
            "total_tasks": len(self._tasks),
            "completed": len(self._completed),
            "failed": len(self._failed),
            "pending": len(self._tasks) - len(self._completed) - len(self._failed),
            "dependency_count": len(self._dependencies),
        }


class TaskOrchestrator:
    """
    Coordinates tasks between main agent and subagents.
    
    Responsibilities:
    - Task decomposition (break complex tasks into subtasks)
    - Subagent assignment based on specialization
    - Progress tracking across sessions
    - Result aggregation
    """
    
    def __init__(
        self,
        session_pool: Optional[SessionAwareSubagentPool] = None,
        memory_manager: Optional[MemoryManager] = None,
        decomposer: Optional[Callable] = None,
        max_concurrent_subtasks: int = 5,
    ):
        """
        Initialize task orchestrator.
        
        Args:
            session_pool: Session-aware subagent pool
            memory_manager: Memory manager for context
            decomposer: Optional custom task decomposer function
            max_concurrent_subtasks: Maximum concurrent subtasks
        """
        self.session_pool = session_pool or get_session_aware_pool()
        self.memory_manager = memory_manager
        self.decomposer = decomposer or self._default_decomposer
        self.max_concurrent_subtasks = max_concurrent_subtasks
        
        self._active_tasks: Dict[str, OrchestratedTask] = {}
        self._task_graphs: Dict[str, TaskGraph] = {}
        self._lock = asyncio.Lock()
        self._state = OrchestratorState.IDLE
    
    async def decompose_task(
        self,
        session_id: str,
        goal: str,
        task_type: str = "general",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> OrchestratedTask:
        """
        Decompose a high-level goal into subtasks.
        
        Args:
            session_id: Session identifier
            goal: High-level goal to decompose
            task_type: Type of task
            metadata: Optional metadata
            
        Returns:
            OrchestratedTask with subtasks
        """
        async with self._lock:
            self._state = OrchestratorState.DECOMPOSING
            
            task_id = f"orch_{int(time.time())}_{session_id[:8]}"
            orchestrated_task = OrchestratedTask(
                task_id=task_id,
                session_id=session_id,
                goal=goal,
                task_type=task_type,
                metadata=metadata or {},
            )
            
            # Get session context for better decomposition
            context = None
            if self.memory_manager:
                context = self.memory_manager.get_session_context(session_id)
            
            # Decompose into subtasks
            subtasks = await self.decomposer(
                goal=goal,
                task_type=task_type,
                context=context,
            )
            
            # Create task graph
            task_graph = TaskGraph()
            for i, subtask in enumerate(subtasks):
                subtask.session_id = session_id
                subtask.task_type = task_type
                task_graph.add_task(subtask)
                orchestrated_task.subtasks.append(subtask.task_id)
                
                # Add sequential dependencies if needed
                if i > 0 and subtask.dependencies:
                    task_graph.add_dependency(
                        subtask.task_id,
                        subtask.dependencies,
                    )
            
            self._active_tasks[task_id] = orchestrated_task
            self._task_graphs[task_id] = task_graph
            self._state = OrchestratorState.EXECUTING
            
            logger.info(
                f"Decomposed task '{task_id}' into {len(subtasks)} subtasks"
            )
            return orchestrated_task
    
    async def execute_and_aggregate(
        self,
        orchestrated_task: OrchestratedTask,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Execute all subtasks and aggregate results.
        
        Args:
            orchestrated_task: Task to execute
            timeout: Optional overall timeout
            
        Returns:
            Aggregated results
        """
        task_graph = self._task_graphs.get(orchestrated_task.task_id)
        if not task_graph:
            raise ValueError(f"Task graph not found for {orchestrated_task.task_id}")
        
        start_time = time.time()
        results = {}
        
        try:
            while True:
                # Check timeout
                if timeout and (time.time() - start_time) > timeout:
                    orchestrated_task.state = OrchestratorState.FAILED
                    orchestrated_task.error = f"Timeout after {timeout}s"
                    break
                
                # Get ready tasks
                ready_tasks = task_graph.get_ready_tasks()
                
                if not ready_tasks:
                    # Check if all tasks are complete
                    stats = task_graph.get_stats()
                    if stats["pending"] == 0:
                        break
                    # Wait for running tasks
                    await asyncio.sleep(0.1)
                    continue
                
                # Execute ready tasks in parallel (up to max_concurrent)
                batch = ready_tasks[:self.max_concurrent_subtasks]
                tasks_to_run = []
                
                for task in batch:
                    task.state = SubagentState.RUNNING
                    tasks_to_run.append(
                        self._execute_subtask(task, orchestrated_task.session_id)
                    )
                
                # Run batch
                batch_results = await asyncio.gather(*tasks_to_run, return_exceptions=True)
                
                # Process results
                for task, result in zip(batch, batch_results):
                    if isinstance(result, Exception):
                        task_graph.mark_failed(task.task_id)
                        results[task.task_id] = {"error": str(result)}
                        logger.error(f"Subtask {task.task_id} failed: {result}")
                    else:
                        task_graph.mark_completed(task.task_id)
                        results[task.task_id] = result
                        logger.debug(f"Subtask {task.task_id} completed")
                
                # Update progress
                stats = task_graph.get_stats()
                total = stats["total_tasks"]
                completed = stats["completed"]
                orchestrated_task.progress = int((completed / total) * 100) if total > 0 else 0
            
            # Determine final state
            stats = task_graph.get_stats()
            if stats["failed"] > 0:
                orchestrated_task.state = OrchestratorState.FAILED
                orchestrated_task.error = f"{stats['failed']} subtasks failed"
            else:
                orchestrated_task.state = OrchestratorState.COMPLETED
            
            orchestrated_task.results = results
            orchestrated_task.completed_at = time.time()
            
        except Exception as e:
            orchestrated_task.state = OrchestratorState.FAILED
            orchestrated_task.error = str(e)
            logger.error(f"Orchestration failed: {e}")
        
        finally:
            self._state = OrchestratorState.IDLE
        
        return results
    
    async def _execute_subtask(
        self,
        task: SubagentTask,
        session_id: str,
    ) -> Any:
        """Execute a single subtask."""
        return await self.session_pool.execute_task(
            session_id=session_id,
            task_type=task.task_type,
            name=task.name,
            input_data=task.input_data,
        )
    
    async def _default_decomposer(
        self,
        goal: str,
        task_type: str,
        context: Optional[SessionContext] = None,
    ) -> List[SubagentTask]:
        """
        Default task decomposer.
        
        Creates a single subtask from the goal.
        Override this or provide custom decomposer for complex decomposition.
        """
        return [
            SubagentTask(
                name=f"execute_{goal[:30]}",
                description=goal,
                task_type=task_type,
                input_data={"goal": goal, "context": context.to_prompt_context() if context else None},
            )
        ]
    
    async def execute_simple(
        self,
        session_id: str,
        goal: str,
        task_type: str = "general",
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Execute a simple task without complex decomposition.
        
        Args:
            session_id: Session identifier
            goal: Task goal
            task_type: Task type
            timeout: Optional timeout
            
        Returns:
            Task results
        """
        orchestrated_task = await self.decompose_task(
            session_id=session_id,
            goal=goal,
            task_type=task_type,
        )
        return await self.execute_and_aggregate(orchestrated_task, timeout)
    
    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get status of an orchestrated task."""
        task = self._active_tasks.get(task_id)
        if not task:
            return None
        
        graph = self._task_graphs.get(task_id)
        graph_stats = graph.get_stats() if graph else {}
        
        return {
            "task_id": task.task_id,
            "session_id": task.session_id,
            "goal": task.goal,
            "state": task.state.value,
            "progress": task.progress,
            "subtask_stats": graph_stats,
            "error": task.error,
        }
    
    def get_active_tasks(self, session_id: Optional[str] = None) -> List[OrchestratedTask]:
        """Get active tasks, optionally filtered by session."""
        tasks = list(self._active_tasks.values())
        if session_id:
            tasks = [t for t in tasks if t.session_id == session_id]
        return tasks
    
    async def cleanup_completed(self, max_age_seconds: float = 3600) -> int:
        """
        Clean up completed tasks older than max_age_seconds.
        
        Returns:
            Number of tasks cleaned up
        """
        async with self._lock:
            to_remove = []
            current_time = time.time()
            
            for task_id, task in self._active_tasks.items():
                if task.is_complete():
                    if task.completed_at and (current_time - task.completed_at) > max_age_seconds:
                        to_remove.append(task_id)
            
            for task_id in to_remove:
                del self._active_tasks[task_id]
                self._task_graphs.pop(task_id, None)
            
            if to_remove:
                logger.info(f"Cleaned up {len(to_remove)} completed tasks")
            
            return len(to_remove)

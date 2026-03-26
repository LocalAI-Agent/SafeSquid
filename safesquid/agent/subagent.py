"""
Subagent System

Background task execution with dedicated subagents.
"""

import asyncio
import logging
import uuid
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum


logger = logging.getLogger(__name__)


class SubagentState(Enum):
    """Subagent states."""
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(Enum):
    """Task priority levels."""
    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


@dataclass
class SubagentTask:
    """Represents a task for a subagent to execute."""
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    input_data: Dict[str, Any] = field(default_factory=dict)
    priority: TaskPriority = TaskPriority.NORMAL
    state: SubagentState = SubagentState.IDLE
    result: Optional[Any] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=lambda: asyncio.get_event_loop().time())
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_done(self) -> bool:
        """Check if task is complete."""
        return self.state in (
            SubagentState.COMPLETED,
            SubagentState.FAILED,
            SubagentState.CANCELLED,
        )


@dataclass
class SubagentConfig:
    """Configuration for a subagent."""
    name: str
    max_concurrent_tasks: int = 1
    task_timeout_seconds: float = 300.0
    enable_logging: bool = True


class Subagent:
    """
    A subagent that executes background tasks.

    Each subagent has its own execution context and can run tasks
    independently of the main agent loop.
    """

    def __init__(
        self,
        config: SubagentConfig,
        executor: Optional[Callable] = None,
    ):
        """
        Initialize a subagent.

        Args:
            config: Subagent configuration
            executor: Optional custom executor function
        """
        self.config = config
        self.executor = executor or self._default_executor
        self._task_queue: asyncio.Queue = asyncio.Queue()
        self._current_task: Optional[SubagentTask] = None
        self._state = SubagentState.IDLE
        self._task_history: List[SubagentTask] = []
        self._running = False
        self._worker_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        """Start the subagent worker."""
        if self._running:
            return

        self._running = True
        self._state = SubagentState.IDLE
        self._worker_task = asyncio.create_task(
            self._worker_loop(),
            name=f"subagent-{self.config.name}",
        )
        logger.info(f"Subagent '{self.config.name}' started")

    async def stop(self) -> None:
        """Stop the subagent gracefully."""
        self._running = False

        if self._current_task:
            self._current_task.state = SubagentState.CANCELLED

        if self._worker_task:
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass

        self._state = SubagentState.IDLE
        logger.info(f"Subagent '{self.config.name}' stopped")

    async def submit(self, task: SubagentTask) -> str:
        """
        Submit a task for execution.

        Args:
            task: Task to execute

        Returns:
            Task ID
        """
        await self._task_queue.put(task)
        logger.debug(f"Submitted task '{task.name}' to subagent '{self.config.name}'")
        return task.task_id

    async def execute(
        self,
        name: str,
        input_data: Dict[str, Any],
        priority: TaskPriority = TaskPriority.NORMAL,
        timeout: Optional[float] = None,
    ) -> Any:
        """
        Execute a task and wait for result.

        Args:
            name: Task name
            input_data: Task input data
            priority: Task priority
            timeout: Optional timeout in seconds

        Returns:
            Task result

        Raises:
            asyncio.TimeoutError: If task times out
            RuntimeError: If task fails
        """
        task = SubagentTask(
            name=name,
            input_data=input_data,
            priority=priority,
        )

        await self._task_queue.put(task)

        # Wait for completion
        while not task.is_done():
            await asyncio.sleep(0.1)

            if timeout:
                elapsed = asyncio.get_event_loop().time() - task.created_at
                if elapsed > timeout:
                    task.state = SubagentState.CANCELLED
                    raise asyncio.TimeoutError(f"Task '{name}' timed out")

        if task.state == SubagentState.FAILED:
            raise RuntimeError(f"Task failed: {task.error}")

        return task.result

    def get_state(self) -> SubagentState:
        """Get current subagent state."""
        return self._state

    def get_stats(self) -> Dict[str, Any]:
        """Get subagent statistics."""
        return {
            "name": self.config.name,
            "state": self._state.value,
            "queue_size": self._task_queue.qsize(),
            "current_task": self._current_task.name if self._current_task else None,
            "completed_tasks": sum(
                1 for t in self._task_history
                if t.state == SubagentState.COMPLETED
            ),
            "failed_tasks": sum(
                1 for t in self._task_history
                if t.state == SubagentState.FAILED
            ),
        }

    async def _worker_loop(self) -> None:
        """Main worker loop."""
        while self._running:
            try:
                # Get task from queue
                task = await asyncio.wait_for(
                    self._task_queue.get(),
                    timeout=1.0,
                )

                # Execute task
                await self._execute_task(task)

                # Add to history
                self._task_history.append(task)

                # Limit history size
                if len(self._task_history) > 100:
                    self._task_history = self._task_history[-100:]

            except asyncio.TimeoutError:
                # No task available, continue
                pass
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Subagent worker error: {e}")

    async def _execute_task(self, task: SubagentTask) -> None:
        """Execute a single task."""
        self._current_task = task
        self._state = SubagentState.RUNNING
        task.state = SubagentState.RUNNING
        task.started_at = asyncio.get_event_loop().time()

        try:
            if self.config.enable_logging:
                logger.info(f"Executing task '{task.name}'")

            # Execute with timeout
            timeout = self.config.task_timeout_seconds
            result = await asyncio.wait_for(
                self.executor(task),
                timeout=timeout,
            )

            task.result = result
            task.state = SubagentState.COMPLETED
            task.progress = 100

            if self.config.enable_logging:
                logger.info(f"Task '{task.name}' completed")

        except asyncio.TimeoutError:
            task.state = SubagentState.FAILED
            task.error = f"Task timed out after {timeout}s"
            logger.error(f"Task '{task.name}' timed out")

        except asyncio.CancelledError:
            task.state = SubagentState.CANCELLED
            logger.info(f"Task '{task.name}' cancelled")
            raise

        except Exception as e:
            task.state = SubagentState.FAILED
            task.error = str(e)
            logger.error(f"Task '{task.name}' failed: {e}")

        finally:
            task.completed_at = asyncio.get_event_loop().time()
            self._current_task = None
            if not self._task_queue.empty():
                self._state = SubagentState.IDLE

    async def _default_executor(self, task: SubagentTask) -> Any:
        """
        Default task executor.

        Override this or provide custom executor for specific task logic.
        """
        # Default implementation just returns the input
        await asyncio.sleep(0.1)  # Simulate work
        return task.input_data


class SubagentPool:
    """
    Pool of subagents for parallel task execution.
    """

    def __init__(self, pool_size: int = 3):
        """
        Initialize subagent pool.

        Args:
            pool_size: Number of subagents in the pool
        """
        self.pool_size = pool_size
        self._subagents: List[Subagent] = []
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the pool."""
        if self._initialized:
            return

        for i in range(self.pool_size):
            config = SubagentConfig(name=f"worker-{i}")
            subagent = Subagent(config)
            await subagent.start()
            self._subagents.append(subagent)

        self._initialized = True
        logger.info(f"Subagent pool initialized with {self.pool_size} workers")

    async def shutdown(self) -> None:
        """Shutdown the pool."""
        for subagent in self._subagents:
            await subagent.stop()
        self._subagents.clear()
        self._initialized = False
        logger.info("Subagent pool shutdown complete")

    async def submit(
        self,
        task: SubagentTask,
        priority: Optional[TaskPriority] = None,
    ) -> str:
        """
        Submit a task to the pool.

        Args:
            task: Task to execute
            priority: Optional priority override

        Returns:
            Task ID
        """
        if not self._initialized:
            await self.initialize()

        if priority:
            task.priority = priority

        # Find subagent with smallest queue
        subagent = min(self._subagents, key=lambda s: s._task_queue.qsize())
        return await subagent.submit(task)

    async def execute(
        self,
        name: str,
        input_data: Dict[str, Any],
        timeout: Optional[float] = None,
    ) -> Any:
        """
        Execute a task and wait for result.

        Args:
            name: Task name
            input_data: Task input data
            timeout: Optional timeout

        Returns:
            Task result
        """
        if not self._initialized:
            await self.initialize()

        task = SubagentTask(name=name, input_data=input_data)
        return await self._subagents[0].execute(task.name, task.input_data, timeout=timeout)

    def get_stats(self) -> Dict[str, Any]:
        """Get pool statistics."""
        return {
            "pool_size": self.pool_size,
            "initialized": self._initialized,
            "workers": [sa.get_stats() for sa in self._subagents],
        }


# Global subagent pool
_default_pool: Optional[SubagentPool] = None


def get_subagent_pool() -> SubagentPool:
    """Get the default subagent pool."""
    global _default_pool
    if _default_pool is None:
        _default_pool = SubagentPool()
    return _default_pool


async def execute_background_task(
    name: str,
    input_data: Dict[str, Any],
    timeout: Optional[float] = None,
) -> Any:
    """Execute a background task using the default pool."""
    pool = get_subagent_pool()
    return await pool.execute(name, input_data, timeout)

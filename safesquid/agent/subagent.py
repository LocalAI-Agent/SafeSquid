"""
Subagent System

Background task execution with dedicated subagents.
Supports specialization and session-aware task assignment.

Optimizations:
- Lazy loading: Create subagents on-demand
- Dynamic scaling: Auto scale based on load
- Priority-based scheduling: High priority tasks first
- Task cancellation: Support graceful cancellation
- Result caching: Cache identical task results
"""

import asyncio
import logging
import uuid
import time
import hashlib
import json
from typing import Any, Dict, List, Optional, Callable, Set, Tuple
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


class SubagentSpecialization(Enum):
    """Subagent specialization types."""
    GENERAL = "general"      # Default, handles any task
    RESEARCH = "research"    # Web search, information gathering
    WRITING = "writing"      # Email drafting, content creation
    CODING = "coding"        # Code generation, debugging
    ANALYSIS = "analysis"    # Data analysis, summarization
    MATH = "math"           # Mathematical calculations


@dataclass
class SpecializationConfig:
    """Configuration for a specialized subagent."""
    type: SubagentSpecialization
    count: int = 1
    max_concurrent_tasks: int = 3
    task_timeout_seconds: float = 300.0
    enable_logging: bool = True


@dataclass
class SubagentTask:
    """Represents a task for a subagent to execute."""
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = ""
    description: str = ""
    session_id: Optional[str] = None  # Associated session
    task_type: str = "general"  # Task type for specialization matching
    input_data: Dict[str, Any] = field(default_factory=dict)
    priority: TaskPriority = TaskPriority.NORMAL
    state: SubagentState = SubagentState.IDLE
    result: Optional[Any] = None
    error: Optional[str] = None
    created_at: float = field(default_factory=lambda: time.time())
    started_at: Optional[float] = None
    completed_at: Optional[float] = None
    progress: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)  # Dependent task IDs
    
    # Cancellation support
    _cancel_event: Optional[asyncio.Event] = field(default=None, repr=False)
    _execution_task: Optional[asyncio.Task] = field(default=None, repr=False)

    def __post_init__(self):
        """Initialize cancellation event."""
        if self._cancel_event is None:
            self._cancel_event = asyncio.Event()

    def is_done(self) -> bool:
        """Check if task is complete."""
        return self.state in (
            SubagentState.COMPLETED,
            SubagentState.FAILED,
            SubagentState.CANCELLED,
        )

    def cancel(self) -> None:
        """Request task cancellation."""
        if self._cancel_event:
            self._cancel_event.set()
        if self._execution_task and not self._execution_task.done():
            self._execution_task.cancel()

    @property
    def is_cancelled(self) -> bool:
        """Check if cancellation was requested."""
        return self._cancel_event.is_set() if self._cancel_event else False

    def get_cache_key(self) -> str:
        """Generate cache key for this task."""
        content = f"{self.task_type}:{self.name}:{json.dumps(self.input_data, sort_keys=True)}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]


@dataclass
class SubagentConfig:
    """Configuration for a subagent."""
    name: str
    specialization: SubagentSpecialization = SubagentSpecialization.GENERAL
    max_concurrent_tasks: int = 3
    task_timeout_seconds: float = 300.0
    enable_logging: bool = True
    session_affinity: bool = True  # Prefer tasks from same session


class Subagent:
    """
    A subagent that executes background tasks.

    Each subagent has its own execution context and can run tasks
    independently of the main agent loop.
    
    Features:
    - Priority-based scheduling (using asyncio.PriorityQueue)
    - Task cancellation support
    - Configurable concurrent task limit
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
        # Use PriorityQueue for priority-based scheduling
        self._task_queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self._current_task: Optional[SubagentTask] = None
        self._state = SubagentState.IDLE
        self._task_history: List[SubagentTask] = []
        self._running = False
        self._worker_task: Optional[asyncio.Task] = None
        self._current_sessions: Set[str] = set()  # Sessions currently being processed

        # Statistics
        self._stats = {
            "tasks_completed": 0,
            "tasks_failed": 0,
            "sessions_served": set(),
        }

    @property
    def specialization(self) -> SubagentSpecialization:
        """Get subagent specialization."""
        return self.config.specialization

    def can_accept_task(self, task: SubagentTask) -> bool:
        """Check if this subagent can accept the task based on specialization."""
        # General subagents can accept any task
        if self.config.specialization == SubagentSpecialization.GENERAL:
            return True
        
        # Check if task type matches specialization
        type_match = task.task_type == self.config.specialization.value
        
        # Check concurrent task limit
        queue_size = self._task_queue.qsize()
        under_limit = queue_size < self.config.max_concurrent_tasks
        
        return type_match and under_limit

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
        # Use priority for ordering (lower value = higher priority)
        # Negate priority so higher priority (CRITICAL=3) comes first
        priority_key = (-task.priority.value, task.created_at)
        await self._task_queue.put((priority_key, task))
        logger.debug(f"Submitted task '{task.name}' (priority={task.priority.name}) to subagent '{self.config.name}'")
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
            asyncio.CancelledError: If task is cancelled
        """
        task = SubagentTask(
            name=name,
            input_data=input_data,
            priority=priority,
        )

        # Submit with priority
        priority_key = (-task.priority.value, task.created_at)
        await self._task_queue.put((priority_key, task))

        # Wait for completion
        while not task.is_done():
            await asyncio.sleep(0.1)

            if timeout:
                elapsed = asyncio.get_event_loop().time() - task.created_at
                if elapsed > timeout:
                    task.cancel()
                    raise asyncio.TimeoutError(f"Task '{name}' timed out")

        if task.state == SubagentState.FAILED:
            raise RuntimeError(f"Task failed: {task.error}")
        
        if task.state == SubagentState.CANCELLED:
            raise asyncio.CancelledError(f"Task '{name}' was cancelled")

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
        """Main worker loop with priority-based task retrieval."""
        while self._running:
            try:
                # Get task from queue (highest priority first)
                priority_key, task = await asyncio.wait_for(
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
        """Execute a single task with cancellation support."""
        self._current_task = task
        self._state = SubagentState.RUNNING
        task.state = SubagentState.RUNNING
        task.started_at = asyncio.get_event_loop().time()
        task._execution_task = asyncio.current_task()

        try:
            if self.config.enable_logging:
                logger.info(f"Executing task '{task.name}' (priority={task.priority.name})")

            # Execute with timeout
            timeout = self.config.task_timeout_seconds
            result = await asyncio.wait_for(
                self.executor(task),
                timeout=timeout,
            )

            # Check if cancelled during execution
            if task.is_cancelled:
                task.state = SubagentState.CANCELLED
                logger.info(f"Task '{task.name}' cancelled after completion")
                return

            task.result = result
            task.state = SubagentState.COMPLETED
            task.progress = 100
            self._stats["tasks_completed"] += 1

            if self.config.enable_logging:
                logger.info(f"Task '{task.name}' completed")

        except asyncio.TimeoutError:
            task.state = SubagentState.FAILED
            task.error = f"Task timed out after {timeout}s"
            self._stats["tasks_failed"] += 1
            logger.error(f"Task '{task.name}' timed out")

        except asyncio.CancelledError:
            task.state = SubagentState.CANCELLED
            logger.info(f"Task '{task.name}' cancelled")
            raise

        except Exception as e:
            task.state = SubagentState.FAILED
            task.error = str(e)
            self._stats["tasks_failed"] += 1
            logger.error(f"Task '{task.name}' failed: {e}")

        finally:
            task.completed_at = asyncio.get_event_loop().time()
            self._current_task = None
            self._state = SubagentState.IDLE

    async def _default_executor(self, task: SubagentTask) -> Any:
        """
        Default task executor.

        Override this or provide custom executor for specific task logic.
        """
        # Default implementation just returns the input
        await asyncio.sleep(0.1)  # Simulate work
        return task.input_data


class TaskCache:
    """
    Task result cache with TTL-based expiration.
    
    Features:
    - LRU-style caching with max size limit
    - TTL-based automatic expiration
    - Cache key generation from task parameters
    """
    
    def __init__(self, max_size: int = 1000, ttl_seconds: float = 3600):
        """
        Initialize task cache.
        
        Args:
            max_size: Maximum number of cached results
            ttl_seconds: Time-to-live for cached results (default: 1 hour)
        """
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache: Dict[str, Tuple[Any, float]] = {}  # key -> (result, timestamp)
        self._access_order: List[str] = []
        self._lock = asyncio.Lock()
        
        # Statistics
        self._hits = 0
        self._misses = 0
    
    def _compute_key(self, task_type: str, name: str, input_data: Dict) -> str:
        """Compute cache key from task parameters."""
        content = f"{task_type}:{name}:{json.dumps(input_data, sort_keys=True)}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]
    
    async def get(self, task_type: str, name: str, input_data: Dict) -> Optional[Any]:
        """
        Get cached result if available and not expired.
        
        Args:
            task_type: Task type
            name: Task name
            input_data: Task input data
            
        Returns:
            Cached result or None
        """
        key = self._compute_key(task_type, name, input_data)
        
        async with self._lock:
            if key in self._cache:
                result, timestamp = self._cache[key]
                if time.time() - timestamp < self.ttl_seconds:
                    # Move to end for LRU
                    self._access_order.remove(key)
                    self._access_order.append(key)
                    self._hits += 1
                    logger.debug(f"Cache hit for task {key}")
                    return result
                else:
                    # Expired, remove from cache
                    del self._cache[key]
                    self._access_order.remove(key)
            
            self._misses += 1
            return None
    
    async def set(self, task_type: str, name: str, input_data: Dict, result: Any) -> None:
        """
        Cache a task result.
        
        Args:
            task_type: Task type
            name: Task name
            input_data: Task input data
            result: Task result to cache
        """
        key = self._compute_key(task_type, name, input_data)
        
        async with self._lock:
            # Remove old entry if exists
            if key in self._cache:
                self._access_order.remove(key)
            
            # Add new entry
            self._cache[key] = (result, time.time())
            self._access_order.append(key)
            
            # Evict oldest entries if over max size
            while len(self._cache) > self.max_size:
                oldest_key = self._access_order.pop(0)
                del self._cache[oldest_key]
    
    async def clear(self) -> None:
        """Clear all cached results."""
        async with self._lock:
            self._cache.clear()
            self._access_order.clear()
    
    async def cleanup_expired(self) -> int:
        """
        Remove expired entries from cache.
        
        Returns:
            Number of entries removed
        """
        async with self._lock:
            current_time = time.time()
            expired_keys = []
            
            for key, (result, timestamp) in self._cache.items():
                if current_time - timestamp >= self.ttl_seconds:
                    expired_keys.append(key)
            
            for key in expired_keys:
                del self._cache[key]
                self._access_order.remove(key)
            
            return len(expired_keys)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        total = self._hits + self._misses
        hit_rate = (self._hits / total * 100) if total > 0 else 0
        return {
            "size": len(self._cache),
            "max_size": self.max_size,
            "hits": self._hits,
            "misses": self._misses,
            "hit_rate": f"{hit_rate:.1f}%",
        }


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


class SessionAwareSubagentPool:
    """
    Session-aware subagent pool with specialization support.

    Features:
    - Specialization-based task assignment
    - Session affinity (prefer same subagent for same session)
    - Load balancing across subagents
    - Task prioritization
    - Lazy loading: Create subagents on-demand
    - Dynamic scaling: Auto scale based on load
    - Result caching: Cache identical task results
    """

    def __init__(
        self,
        specializations: Optional[List[SpecializationConfig]] = None,
        default_pool_size: int = 2,
        auto_scale: bool = True,
        min_instances_per_type: int = 1,
        max_instances_per_type: int = 10,
        load_threshold: float = 0.8,
        scale_down_threshold: float = 0.3,
        cache_enabled: bool = True,
        cache_max_size: int = 1000,
        cache_ttl_seconds: float = 3600,
    ):
        """
        Initialize session-aware subagent pool.

        Args:
            specializations: List of specialization configurations
            default_pool_size: Number of general subagents if no specializations
            auto_scale: Enable automatic scaling
            min_instances_per_type: Minimum instances per specialization type
            max_instances_per_type: Maximum instances per specialization type
            load_threshold: Load factor to trigger scale up (0.8 = 80%)
            scale_down_threshold: Load factor to trigger scale down (0.3 = 30%)
            cache_enabled: Enable task result caching
            cache_max_size: Maximum cached results
            cache_ttl_seconds: Cache TTL in seconds
        """
        self.specializations = specializations or []
        self.default_pool_size = default_pool_size
        
        # Auto-scaling configuration
        self.auto_scale = auto_scale
        self.min_instances_per_type = min_instances_per_type
        self.max_instances_per_type = max_instances_per_type
        self.load_threshold = load_threshold
        self.scale_down_threshold = scale_down_threshold
        
        # Cache configuration
        self.cache_enabled = cache_enabled
        self._cache = TaskCache(cache_max_size, cache_ttl_seconds) if cache_enabled else None
        
        self._subagents: List[Subagent] = []
        self._specialized_subagents: Dict[SubagentSpecialization, List[Subagent]] = {}
        self._session_to_subagent: Dict[str, str] = {}  # session_id -> subagent_id
        self._initialized = False
        self._lock = asyncio.Lock()
        
        # Scaling state
        self._scaling_lock = asyncio.Lock()
        self._last_scale_time: Dict[SubagentSpecialization, float] = {}
        self._scale_cooldown_seconds = 30.0  # Prevent rapid scaling

        # Initialize specialization mapping
        for spec in SubagentSpecialization:
            self._specialized_subagents[spec] = []
    
    async def initialize(self) -> None:
        """
        Initialize the pool with minimum subagents (lazy loading).
        
        Only creates minimum instances per specialization type.
        Additional instances are created on-demand based on load.
        """
        if self._initialized:
            return

        async with self._lock:
            # Create minimum specialized subagents (lazy loading)
            for spec_config in self.specializations:
                # Only create minimum instances initially
                count = max(1, spec_config.count // 2)  # Start with half
                count = max(count, self.min_instances_per_type)
                
                for i in range(count):
                    config = SubagentConfig(
                        name=f"{spec_config.type.value}-{i}",
                        specialization=spec_config.type,
                        max_concurrent_tasks=spec_config.max_concurrent_tasks,
                        task_timeout_seconds=spec_config.task_timeout_seconds,
                        enable_logging=spec_config.enable_logging,
                    )
                    subagent = Subagent(config)
                    await subagent.start()
                    self._subagents.append(subagent)
                    self._specialized_subagents[spec_config.type].append(subagent)

            # Create default general subagents (minimum)
            if not self.specializations:
                count = max(1, self.default_pool_size // 2)
                count = max(count, self.min_instances_per_type)
                
                for i in range(count):
                    config = SubagentConfig(
                        name=f"general-{i}",
                        specialization=SubagentSpecialization.GENERAL,
                    )
                    subagent = Subagent(config)
                    await subagent.start()
                    self._subagents.append(subagent)
                    self._specialized_subagents[SubagentSpecialization.GENERAL].append(subagent)

            self._initialized = True
            logger.info(
                f"SessionAwareSubagentPool initialized with {len(self._subagents)} subagents (lazy loading)"
            )
    
    async def shutdown(self) -> None:
        """Shutdown the pool gracefully."""
        async with self._lock:
            for subagent in self._subagents:
                await subagent.stop()
            self._subagents.clear()
            for spec in self._specialized_subagents:
                self._specialized_subagents[spec].clear()
            self._session_to_subagent.clear()
            self._initialized = False
            logger.info("SessionAwareSubagentPool shutdown complete")

    async def _create_subagent(self, specialization: SubagentSpecialization) -> Subagent:
        """
        Create a new subagent of the given specialization.
        
        Args:
            specialization: Specialization type
            
        Returns:
            New subagent instance
        """
        # Find the next available index
        existing = self._specialized_subagents.get(specialization, [])
        index = len(existing)
        
        config = SubagentConfig(
            name=f"{specialization.value}-{index}",
            specialization=specialization,
        )
        subagent = Subagent(config)
        await subagent.start()
        
        self._subagents.append(subagent)
        if specialization not in self._specialized_subagents:
            self._specialized_subagents[specialization] = []
        self._specialized_subagents[specialization].append(subagent)
        
        logger.info(f"Created new subagent '{config.name}' (dynamic scaling)")
        return subagent

    async def _scale_up(self, specialization: SubagentSpecialization) -> None:
        """
        Scale up by creating additional subagent instances.
        
        Args:
            specialization: Specialization type to scale
        """
        async with self._scaling_lock:
            # Check cooldown
            last_scale = self._last_scale_time.get(specialization, 0)
            if time.time() - last_scale < self._scale_cooldown_seconds:
                return
            
            current_count = len(self._specialized_subagents.get(specialization, []))
            
            # Check if under max limit
            if current_count >= self.max_instances_per_type:
                logger.warning(f"Cannot scale up {specialization.value}: at max instances ({current_count})")
                return
            
            # Create new subagent
            await self._create_subagent(specialization)
            self._last_scale_time[specialization] = time.time()
            
            logger.info(f"Scaled up {specialization.value} to {current_count + 1} instances")

    async def _scale_down(self, specialization: SubagentSpecialization) -> None:
        """
        Scale down by removing idle subagent instances.
        
        Args:
            specialization: Specialization type to scale
        """
        async with self._scaling_lock:
            # Check cooldown
            last_scale = self._last_scale_time.get(specialization, 0)
            if time.time() - last_scale < self._scale_cooldown_seconds:
                return
            
            subagents = self._specialized_subagents.get(specialization, [])
            current_count = len(subagents)
            
            # Check if above minimum
            if current_count <= self.min_instances_per_type:
                return
            
            # Find idle subagents (empty queue and IDLE state)
            idle_subagents = [
                sa for sa in subagents
                if sa._state == SubagentState.IDLE and sa._task_queue.empty()
            ]
            
            if idle_subagents:
                # Stop the first idle subagent
                subagent = idle_subagents[0]
                await subagent.stop()
                
                self._subagents.remove(subagent)
                subagents.remove(subagent)
                self._last_scale_time[specialization] = time.time()
                
                logger.info(f"Scaled down {specialization.value} to {current_count - 1} instances")

    async def _check_and_scale(self, specialization: SubagentSpecialization) -> None:
        """
        Check load and scale up/down if needed.
        
        Args:
            specialization: Specialization type to check
        """
        if not self.auto_scale:
            return
        
        subagents = self._specialized_subagents.get(specialization, [])
        if not subagents:
            return
        
        # Calculate average load (queue utilization)
        total_queue = sum(sa._task_queue.qsize() for sa in subagents)
        total_capacity = sum(sa.config.max_concurrent_tasks for sa in subagents)
        
        if total_capacity == 0:
            return
        
        load_factor = total_queue / total_capacity
        
        if load_factor >= self.load_threshold:
            # High load - scale up
            await self._scale_up(specialization)
        elif load_factor <= self.scale_down_threshold:
            # Low load - scale down
            await self._scale_down(specialization)

    async def assign_subagent(self, session_id: str, task_type: str) -> Subagent:
        """
        Assign optimal subagent based on session history and task type.
        
        Features:
        - Session affinity
        - Specialization-based assignment
        - Dynamic scaling trigger
        
        Args:
            session_id: Session identifier
            task_type: Type of task (matches specialization)

        Returns:
            Assigned subagent
        """
        if not self._initialized:
            await self.initialize()

        target_spec = self._get_specialization_for_task(task_type)
        available_subagents = self._specialized_subagents.get(target_spec, [])

        # Lazy loading: Create subagent if none exists
        if not available_subagents:
            logger.info(f"No subagents for {target_spec.value}, creating new one (lazy loading)")
            new_subagent = await self._create_subagent(target_spec)
            self._session_to_subagent[session_id] = new_subagent.config.name
            return new_subagent

        # Check session affinity first
        if session_id in self._session_to_subagent:
            subagent_id = self._session_to_subagent[session_id]
            for subagent in available_subagents:
                if subagent.config.name == subagent_id:
                    if subagent.can_accept_task(SubagentTask(task_type=task_type)):
                        return subagent

        # Check load and trigger dynamic scaling
        if self.auto_scale:
            await self._check_and_scale(target_spec)
            # Refresh available_subagents after potential scaling
            available_subagents = self._specialized_subagents.get(target_spec, [])

        # Find subagent with smallest queue that can accept the task
        task = SubagentTask(task_type=task_type, session_id=session_id)
        for subagent in sorted(available_subagents, key=lambda s: s._task_queue.qsize()):
            if subagent.can_accept_task(task):
                # Record session affinity
                self._session_to_subagent[session_id] = subagent.config.name
                return subagent

        # If no subagent can accept, return the one with smallest queue
        subagent = min(available_subagents, key=lambda s: s._task_queue.qsize())
        self._session_to_subagent[session_id] = subagent.config.name
        return subagent
    
    async def submit_task(
        self,
        session_id: str,
        task_type: str,
        name: str,
        input_data: Dict[str, Any],
        priority: TaskPriority = TaskPriority.NORMAL,
        description: str = "",
        use_cache: bool = True,
    ) -> str:
        """
        Submit a task to the pool with session awareness.
        
        Args:
            session_id: Session identifier
            task_type: Type of task for specialization matching
            name: Task name
            input_data: Task input data
            priority: Task priority
            description: Task description
            use_cache: Whether to use result caching

        Returns:
            Task ID
        """
        # Check cache first
        if use_cache and self.cache_enabled:
            cached_result = await self._cache.get(task_type, name, input_data)
            if cached_result is not None:
                logger.debug(f"Cache hit for task '{name}', returning cached result")
                # Create a completed task with cached result
                task = SubagentTask(
                    name=name,
                    description=description,
                    session_id=session_id,
                    task_type=task_type,
                    input_data=input_data,
                    priority=priority,
                    state=SubagentState.COMPLETED,
                    result=cached_result,
                )
                return task.task_id

        subagent = await self.assign_subagent(session_id, task_type)

        task = SubagentTask(
            name=name,
            description=description,
            session_id=session_id,
            task_type=task_type,
            input_data=input_data,
            priority=priority,
        )

        await subagent.submit(task)
        logger.debug(
            f"Submitted task '{name}' to subagent '{subagent.config.name}' "
            f"for session '{session_id}'"
        )
        return task.task_id

    async def execute_task(
        self,
        session_id: str,
        task_type: str,
        name: str,
        input_data: Dict[str, Any],
        timeout: Optional[float] = None,
        priority: TaskPriority = TaskPriority.NORMAL,
        use_cache: bool = True,
    ) -> Any:
        """
        Execute a task and wait for result.
        
        Args:
            session_id: Session identifier
            task_type: Type of task
            name: Task name
            input_data: Task input data
            timeout: Optional timeout in seconds
            priority: Task priority
            use_cache: Whether to use result caching

        Returns:
            Task result
        """
        # Check cache first
        if use_cache and self.cache_enabled:
            cached_result = await self._cache.get(task_type, name, input_data)
            if cached_result is not None:
                logger.debug(f"Cache hit for task '{name}', returning cached result")
                return cached_result

        subagent = await self.assign_subagent(session_id, task_type)

        task = SubagentTask(
            name=name,
            session_id=session_id,
            task_type=task_type,
            input_data=input_data,
            priority=priority,
        )

        result = await subagent.execute(
            name=task.name,
            input_data=task.input_data,
            timeout=timeout,
        )

        # Cache the result
        if use_cache and self.cache_enabled:
            await self._cache.set(task_type, name, input_data, result)

        return result
    
    def _get_specialization_for_task(self, task_type: str) -> SubagentSpecialization:
        """Get specialization type for a task type string."""
        try:
            return SubagentSpecialization(task_type)
        except ValueError:
            return SubagentSpecialization.GENERAL
    
    def get_stats(self) -> Dict[str, Any]:
        """Get pool statistics with cache and scaling info."""
        return {
            "total_subagents": len(self._subagents),
            "initialized": self._initialized,
            "session_affinity_count": len(self._session_to_subagent),
            "specializations": {
                spec.value: len(subagents)
                for spec, subagents in self._specialized_subagents.items()
            },
            "workers": [sa.get_stats() for sa in self._subagents],
            "auto_scale": {
                "enabled": self.auto_scale,
                "min_instances": self.min_instances_per_type,
                "max_instances": self.max_instances_per_type,
                "load_threshold": self.load_threshold,
                "scale_down_threshold": self.scale_down_threshold,
            },
            "cache": self._cache.get_stats() if self._cache else {"enabled": False},
        }
    
    def release_session(self, session_id: str) -> None:
        """Release session affinity (call when session ends)."""
        self._session_to_subagent.pop(session_id, None)


# Global subagent pool instances
_default_pool: Optional[SubagentPool] = None
_session_aware_pool: Optional[SessionAwareSubagentPool] = None


def get_subagent_pool() -> SubagentPool:
    """Get the default subagent pool."""
    global _default_pool
    if _default_pool is None:
        _default_pool = SubagentPool()
    return _default_pool


def get_session_aware_pool() -> SessionAwareSubagentPool:
    """Get the session-aware subagent pool."""
    global _session_aware_pool
    if _session_aware_pool is None:
        _session_aware_pool = SessionAwareSubagentPool()
    return _session_aware_pool


async def execute_background_task(
    name: str,
    input_data: Dict[str, Any],
    timeout: Optional[float] = None,
) -> Any:
    """Execute a background task using the default pool."""
    pool = get_subagent_pool()
    return await pool.execute(name, input_data, timeout)

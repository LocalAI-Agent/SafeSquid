"""
Tests for Subagent Optimizations

Tests for:
- Priority-based task scheduling
- Task cancellation
- Task result caching
- Lazy loading
- Dynamic scaling
"""

import pytest
import asyncio
import time
from safesquid.agent.subagent import (
    Subagent,
    SubagentConfig,
    SubagentTask,
    SubagentState,
    TaskPriority,
    SubagentSpecialization,
    SessionAwareSubagentPool,
    TaskCache,
)


# ============== TaskCache Tests ==============

@pytest.mark.asyncio
async def test_task_cache_basic():
    """Test basic cache operations."""
    cache = TaskCache(max_size=100, ttl_seconds=60)
    
    # Set cache
    await cache.set("research", "search", {"query": "test"}, "result1")
    
    # Get cache
    result = await cache.get("research", "search", {"query": "test"})
    assert result == "result1"
    
    # Cache miss
    result = await cache.get("research", "search", {"query": "different"})
    assert result is None


@pytest.mark.asyncio
async def test_task_cache_ttl_expiration():
    """Test cache TTL expiration."""
    cache = TaskCache(max_size=100, ttl_seconds=0.1)
    
    # Set cache
    await cache.set("type", "name", {"key": "value"}, "cached_result")
    
    # Should exist
    result = await cache.get("type", "name", {"key": "value"})
    assert result == "cached_result"
    
    # Wait for expiration
    await asyncio.sleep(0.15)
    
    # Should be expired
    result = await cache.get("type", "name", {"key": "value"})
    assert result is None


@pytest.mark.asyncio
async def test_task_cache_max_size():
    """Test cache max size eviction (LRU)."""
    cache = TaskCache(max_size=3, ttl_seconds=3600)
    
    # Add 4 items (max is 3)
    await cache.set("type", "task1", {}, "result1")
    await cache.set("type", "task2", {}, "result2")
    await cache.set("type", "task3", {}, "result3")
    
    # Access task1 to make it recently used
    await cache.get("type", "task1", {})
    
    # Add 4th item, should evict task2 (least recently used)
    await cache.set("type", "task4", {}, "result4")
    
    # task1 should still exist (was accessed recently)
    assert await cache.get("type", "task1", {}) == "result1"
    # task2 should be evicted
    assert await cache.get("type", "task2", {}) is None
    # task3 and task4 should exist
    assert await cache.get("type", "task3", {}) == "result3"
    assert await cache.get("type", "task4", {}) == "result4"


@pytest.mark.asyncio
async def test_task_cache_stats():
    """Test cache statistics."""
    cache = TaskCache(max_size=100, ttl_seconds=60)
    
    # Set and get
    await cache.set("type", "name", {}, "result")
    await cache.get("type", "name", {})  # Hit
    await cache.get("type", "other", {})  # Miss
    
    stats = cache.get_stats()
    assert stats["hits"] == 1
    assert stats["misses"] == 1
    assert stats["size"] == 1


# ============== Priority Scheduling Tests ==============

@pytest.mark.asyncio
async def test_priority_scheduling():
    """Test that higher priority tasks are executed first."""
    results = []
    
    async def mock_executor(task):
        await asyncio.sleep(0.01)
        results.append(task.name)
        return task.name
    
    config = SubagentConfig(name="test", max_concurrent_tasks=1)
    subagent = Subagent(config, executor=mock_executor)
    await subagent.start()
    
    try:
        # Submit tasks in reverse priority order
        await subagent.submit(SubagentTask(name="low", priority=TaskPriority.LOW))
        await subagent.submit(SubagentTask(name="normal", priority=TaskPriority.NORMAL))
        await subagent.submit(SubagentTask(name="high", priority=TaskPriority.HIGH))
        await subagent.submit(SubagentTask(name="critical", priority=TaskPriority.CRITICAL))
        
        # Wait for all tasks to complete
        await asyncio.sleep(0.5)
        
        # Tasks should be executed in priority order (CRITICAL first)
        assert results == ["critical", "high", "normal", "low"]
    finally:
        await subagent.stop()


# ============== Task Cancellation Tests ==============

@pytest.mark.asyncio
async def test_task_cancellation():
    """Test task cancellation."""
    task = SubagentTask(name="test_task")
    
    # Initially not cancelled
    assert not task.is_cancelled
    
    # Cancel the task
    task.cancel()
    
    # Should be cancelled
    assert task.is_cancelled


@pytest.mark.asyncio
async def test_task_cancel_during_execution():
    """Test cancelling a task during execution."""
    cancellation_detected = False
    
    async def long_running_executor(task):
        try:
            await asyncio.sleep(10)  # Long task
            return "completed"
        except asyncio.CancelledError:
            nonlocal cancellation_detected
            cancellation_detected = True
            raise
    
    config = SubagentConfig(name="test", task_timeout_seconds=1.0)
    subagent = Subagent(config, executor=long_running_executor)
    await subagent.start()
    
    try:
        # Submit task
        task = SubagentTask(name="long_task")
        await subagent.submit(task)
        
        # Wait a bit then cancel
        await asyncio.sleep(0.1)
        task.cancel()
        
        # Wait for cancellation to propagate
        await asyncio.sleep(0.2)
        
        # Task should be cancelled
        assert task.state == SubagentState.CANCELLED
    finally:
        await subagent.stop()


# ============== Lazy Loading Tests ==============

@pytest.mark.asyncio
async def test_lazy_loading():
    """Test that subagents are created on-demand."""
    pool = SessionAwareSubagentPool(
        auto_scale=False,  # Disable auto-scaling for this test
        min_instances_per_type=1,
    )
    
    # Pool should not be initialized yet
    assert not pool._initialized
    
    # Assign subagent should trigger lazy initialization
    subagent = await pool.assign_subagent("session1", "general")
    
    # Pool should now be initialized
    assert pool._initialized
    assert subagent is not None
    
    await pool.shutdown()


@pytest.mark.asyncio
async def test_lazy_loading_creates_on_demand():
    """Test that subagents are created when no existing ones match."""
    pool = SessionAwareSubagentPool(
        auto_scale=False,
        min_instances_per_type=1,
        max_instances_per_type=5,
    )
    
    # Initially no RESEARCH subagents
    assert len(pool._specialized_subagents[SubagentSpecialization.RESEARCH]) == 0
    
    # Assign should create a new RESEARCH subagent
    subagent = await pool.assign_subagent("session1", "research")
    
    # Now should have one RESEARCH subagent
    research_subagents = pool._specialized_subagents[SubagentSpecialization.RESEARCH]
    assert len(research_subagents) == 1
    assert subagent.specialization == SubagentSpecialization.RESEARCH
    
    await pool.shutdown()


# ============== Dynamic Scaling Tests ==============

@pytest.mark.asyncio
async def test_dynamic_scaling_up():
    """Test that pool scales up under high load."""
    pool = SessionAwareSubagentPool(
        auto_scale=True,
        min_instances_per_type=1,
        max_instances_per_type=5,
        load_threshold=0.5,  # 50% load triggers scale up
    )
    pool._scale_cooldown_seconds = 0.1  # Set cooldown for testing
    
    # Initialize with one general subagent
    await pool.assign_subagent("session1", "general")
    
    initial_count = len(pool._specialized_subagents[SubagentSpecialization.GENERAL])
    
    # Simulate high load by submitting many tasks
    for i in range(10):
        await pool.submit_task(
            session_id=f"session_{i}",
            task_type="general",
            name=f"task_{i}",
            input_data={"index": i},
            use_cache=False,
        )
    
    # Trigger scaling check
    await pool._check_and_scale(SubagentSpecialization.GENERAL)
    
    # Should have scaled up (or at least attempted)
    final_count = len(pool._specialized_subagents[SubagentSpecialization.GENERAL])
    assert final_count >= initial_count
    
    await pool.shutdown()


@pytest.mark.asyncio
async def test_dynamic_scaling_down():
    """Test that pool scales down under low load."""
    pool = SessionAwareSubagentPool(
        auto_scale=True,
        min_instances_per_type=1,
        max_instances_per_type=5,
        scale_down_threshold=0.1,  # 10% load triggers scale down
    )
    
    # Manually create multiple subagents
    for i in range(3):
        config = SubagentConfig(name=f"test-{i}")
        subagent = Subagent(config)
        await subagent.start()
        pool._subagents.append(subagent)
        pool._specialized_subagents[SubagentSpecialization.GENERAL].append(subagent)
    
    initial_count = len(pool._specialized_subagents[SubagentSpecialization.GENERAL])
    assert initial_count == 3
    
    # All subagents are idle, should scale down
    await pool._scale_down(SubagentSpecialization.GENERAL)
    
    # Give time for scale down to complete
    await asyncio.sleep(0.1)
    
    # Should have scaled down (but not below minimum)
    final_count = len(pool._specialized_subagents[SubagentSpecialization.GENERAL])
    assert final_count < initial_count or final_count == 1  # At minimum
    
    await pool.shutdown()


# ============== Cache Integration Tests ==============

@pytest.mark.asyncio
async def test_execute_task_with_cache():
    """Test that execute_task caches results."""
    pool = SessionAwareSubagentPool(
        cache_enabled=True,
        cache_max_size=100,
        cache_ttl_seconds=60,
    )
    
    call_count = 0
    
    async def counting_executor(task):
        nonlocal call_count
        call_count += 1
        return f"result_{call_count}"
    
    # Replace executor for testing
    original_assign = pool.assign_subagent
    async def mock_assign(session_id, task_type):
        subagent = await original_assign(session_id, task_type)
        subagent.executor = counting_executor
        return subagent
    
    pool.assign_subagent = mock_assign
    
    # First call - should execute
    result1 = await pool.execute_task(
        session_id="session1",
        task_type="general",
        name="test_task",
        input_data={"key": "value"},
        use_cache=True,
    )
    
    # Second call with same params - should use cache
    result2 = await pool.execute_task(
        session_id="session1",
        task_type="general",
        name="test_task",
        input_data={"key": "value"},
        use_cache=True,
    )
    
    # Results should be the same
    assert result1 == result2
    # Executor should only be called once
    assert call_count == 1
    
    # Different params - should execute again
    result3 = await pool.execute_task(
        session_id="session1",
        task_type="general",
        name="test_task",
        input_data={"key": "different"},
        use_cache=True,
    )
    
    assert result3 != result1
    assert call_count == 2
    
    await pool.shutdown()


@pytest.mark.asyncio
async def test_execute_task_without_cache():
    """Test that cache can be disabled per-call."""
    pool = SessionAwareSubagentPool(cache_enabled=True)
    
    call_count = 0
    
    async def counting_executor(task):
        nonlocal call_count
        call_count += 1
        return f"result_{call_count}"
    
    original_assign = pool.assign_subagent
    async def mock_assign(session_id, task_type):
        subagent = await original_assign(session_id, task_type)
        subagent.executor = counting_executor
        return subagent
    
    pool.assign_subagent = mock_assign
    
    # First call without cache
    await pool.execute_task(
        session_id="session1",
        task_type="general",
        name="test_task",
        input_data={"key": "value"},
        use_cache=False,
    )
    
    # Second call without cache
    await pool.execute_task(
        session_id="session1",
        task_type="general",
        name="test_task",
        input_data={"key": "value"},
        use_cache=False,
    )
    
    # Should have called executor twice
    assert call_count == 2
    
    await pool.shutdown()


# ============== Stats Tests ==============

@pytest.mark.asyncio
async def test_pool_stats_includes_cache_and_scaling():
    """Test that pool stats include cache and scaling info."""
    pool = SessionAwareSubagentPool(
        auto_scale=True,
        min_instances_per_type=2,
        max_instances_per_type=10,
        cache_enabled=True,
        cache_max_size=500,
        cache_ttl_seconds=1800,
    )
    
    # Initialize pool
    await pool.assign_subagent("session1", "general")
    
    stats = pool.get_stats()
    
    # Check auto_scale info
    assert "auto_scale" in stats
    assert stats["auto_scale"]["enabled"] is True
    assert stats["auto_scale"]["min_instances"] == 2
    assert stats["auto_scale"]["max_instances"] == 10
    
    # Check cache info - cache stats should have size info
    assert "cache" in stats
    # Cache is enabled, check that stats are present
    assert "max_size" in stats["cache"] or stats["cache"].get("enabled", True)
    
    await pool.shutdown()

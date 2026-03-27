"""
Tests for Simplified SafeSquid Components

Tests for simplified components that exist in the codebase.
Note: Some simplified architecture components are not yet implemented.
"""

import pytest
import asyncio
from pathlib import Path
import tempfile
import shutil
import time

# Bus tests - these work now
from safesquid.bus import EventBus, get_event_bus, on, off, emit

# Session tests - use existing Session classes
from safesquid.session import Session, SessionState, SessionConfig, get_session

# Note: The following are not yet implemented:
# - SingleUserSession
# - BackgroundTaskQueue  
# - SimpleScheduler
# - SimpleHeartbeat
# These tests are skipped until implementation is complete


# ============================================================================
# EventBus Tests
# ============================================================================

class TestEventBus:
    """Tests for EventBus."""

    def test_on_off(self):
        """Test registering and removing listeners."""
        bus = EventBus()

        def handler(data):
            pass

        bus.on("test_event", handler)
        assert bus.has_listeners("test_event")
        assert bus.listener_count("test_event") == 1

        bus.off("test_event", handler)
        assert not bus.has_listeners("test_event")

    @pytest.mark.asyncio
    async def test_emit(self):
        """Test emitting events."""
        bus = EventBus()
        received = []
        
        def handler(data):
            received.append(data)
        
        bus.on("test_event", handler)
        await bus.emit("test_event", "hello")
        
        assert received == ["hello"]

    @pytest.mark.asyncio
    async def test_emit_async_handler(self):
        """Test emitting with async handler."""
        bus = EventBus()
        received = []
        
        async def async_handler(data):
            await asyncio.sleep(0.01)
            received.append(data)
        
        bus.on("test_event", async_handler)
        await bus.emit("test_event", "async_hello")
        
        assert received == ["async_hello"]

    @pytest.mark.asyncio
    async def test_emit_error_handling(self):
        """Test error handling in event emission."""
        bus = EventBus()
        
        def failing_handler(data):
            raise ValueError("Test error")
        
        bus.on("test_event", failing_handler)
        
        # Should not raise
        await bus.emit("test_event", "data")

    def test_clear(self):
        """Test clearing listeners."""
        bus = EventBus()
        
        bus.on("event1", lambda: None)
        bus.on("event2", lambda: None)
        
        bus.clear("event1")
        assert not bus.has_listeners("event1")
        assert bus.has_listeners("event2")
        
        bus.clear()
        assert not bus.has_listeners("event2")

    @pytest.mark.asyncio
    async def test_global_functions(self):
        """Test global convenience functions."""
        received = []

        def handler(data):
            received.append(data)

        on("global_test", handler)
        await emit("global_test", "hello")

        assert received == ["hello"]

        off("global_test", handler)


# ============================================================================
# SingleUserSession Tests (NOT YET IMPLEMENTED)
# ============================================================================

@pytest.mark.skip(reason="SingleUserSession not yet implemented")
class TestSingleUserSession:
    """Tests for SingleUserSession."""

    @pytest.mark.asyncio
    async def test_singleton(self):
        """Test singleton pattern."""
        session1 = SingleUserSession()
        session2 = SingleUserSession()
        
        assert session1 is session2

    @pytest.mark.asyncio
    async def test_auto_create(self):
        """Test auto-creation of session."""
        # Reset singleton
        SingleUserSession._instance = None
        SingleUserSession._session = None
        
        session = SingleUserSession()
        sess = await session.get()
        
        assert sess is not None
        assert sess.session_id.startswith("sess_")

    @pytest.mark.asyncio
    async def test_update(self):
        """Test updating session."""
        SingleUserSession._instance = None
        SingleUserSession._session = None
        
        session = SingleUserSession()
        await session.update(metadata={"key": "value"})
        
        sess = await session.get()
        assert sess.metadata["key"] == "value"

    @pytest.mark.asyncio
    async def test_record_activity(self):
        """Test recording activity."""
        SingleUserSession._instance = None
        SingleUserSession._session = None
        
        session = SingleUserSession()
        await session.record_activity()
        
        sess = await session.get()
        assert sess.message_count >= 1

    @pytest.mark.asyncio
    async def test_close(self):
        """Test closing session."""
        SingleUserSession._instance = None
        SingleUserSession._session = None
        
        session = SingleUserSession()
        await session.get()
        await session.close()
        
        stats = await session.get_stats()
        assert stats["has_session"] is True

    @pytest.mark.asyncio
    async def test_reset(self):
        """Test resetting session."""
        SingleUserSession._instance = None
        SingleUserSession._session = None
        
        session = SingleUserSession()
        sess1 = await session.get()
        sess2 = await session.reset()
        
        assert sess1.session_id != sess2.session_id

    @pytest.mark.asyncio
    async def test_expiry(self):
        """Test session expiry."""
        SingleUserSession._instance = None
        SingleUserSession._session = None
        
        config = SessionConfig(idle_timeout_seconds=1)
        session = SingleUserSession(config)
        
        await session.get()
        await asyncio.sleep(1.5)
        
        # Should auto-renew
        sess = await session.get()
        assert sess is not None


# ============================================================================
# BackgroundTaskQueue Tests (NOT YET IMPLEMENTED)
# ============================================================================

@pytest.mark.skip(reason="BackgroundTaskQueue not yet implemented")
class TestBackgroundTaskQueue:
    """Tests for BackgroundTaskQueue."""

    @pytest.mark.asyncio
    async def test_submit_and_wait(self):
        """Test submitting and waiting for task."""
        queue = BackgroundTaskQueue()
        await queue.start()
        
        def simple_task(x):
            return x * 2
        
        task_id = await queue.submit(simple_task, 5, name="test_task")
        result = await queue.wait(task_id)
        
        assert result == 10
        
        await queue.stop()

    @pytest.mark.asyncio
    async def test_async_task(self):
        """Test async task execution."""
        queue = BackgroundTaskQueue()
        await queue.start()
        
        async def async_task(x):
            await asyncio.sleep(0.01)
            return x + 1
        
        task_id = await queue.submit(async_task, 10, name="async_test")
        result = await queue.wait(task_id)
        
        assert result == 11
        
        await queue.stop()

    @pytest.mark.asyncio
    async def test_priority(self):
        """Test task priority."""
        queue = BackgroundTaskQueue()
        await queue.start()
        
        results = []
        
        def record_task(name):
            results.append(name)
            time.sleep(0.05)
        
        # Submit low priority first
        await queue.submit(record_task, "low", priority=TaskPriority.LOW)
        # Submit high priority second
        await queue.submit(record_task, "high", priority=TaskPriority.HIGH)
        
        await asyncio.sleep(0.5)
        await queue.stop()
        
        # High priority should execute first
        assert results[0] == "high"

    @pytest.mark.asyncio
    async def test_cancel(self):
        """Test cancelling task."""
        queue = BackgroundTaskQueue()
        await queue.start()
        
        def slow_task():
            time.sleep(10)
        
        task_id = await queue.submit(slow_task, name="slow")
        
        # Wait a bit for task to start
        await asyncio.sleep(0.1)
        
        # Try to cancel (may fail if already running)
        await queue.cancel(task_id)
        
        await queue.stop()

    @pytest.mark.asyncio
    async def test_stats(self):
        """Test queue statistics."""
        queue = BackgroundTaskQueue()
        
        stats = queue.get_stats()
        assert "running" in stats
        assert "queue_size" in stats
        
        await queue.start()
        stats = queue.get_stats()
        assert stats["running"] is True
        
        await queue.stop()

    @pytest.mark.asyncio
    async def test_timeout(self):
        """Test task timeout."""
        config = TaskQueueConfig(task_timeout_seconds=0.1)
        queue = BackgroundTaskQueue(config)
        await queue.start()
        
        def slow_task():
            time.sleep(10)
        
        task_id = await queue.submit(slow_task, name="timeout_test")
        
        # Task will fail with timeout, wait should raise RuntimeError
        with pytest.raises(RuntimeError, match="timed out"):
            await queue.wait(task_id, timeout=1.0)
        
        await queue.stop()


# ============================================================================
# SimpleScheduler Tests (NOT YET IMPLEMENTED)
# ============================================================================

@pytest.mark.skip(reason="SimpleScheduler not yet implemented")
class TestSimpleScheduler:
    """Tests for SimpleScheduler."""

    def test_add_task(self):
        """Test adding a task."""
        scheduler = SimpleScheduler()
        
        task_id = scheduler.add("test_task", interval_seconds=60, handler=lambda: None)
        
        assert task_id is not None
        
        tasks = scheduler.list_tasks()
        assert len(tasks) == 1
        assert tasks[0]["name"] == "test_task"

    def test_remove_task(self):
        """Test removing a task."""
        scheduler = SimpleScheduler()
        scheduler.add("test_task", interval_seconds=60, handler=lambda: None)
        
        assert scheduler.remove("test_task") is True
        assert scheduler.remove("nonexistent") is False

    def test_enable_disable(self):
        """Test enable/disable."""
        scheduler = SimpleScheduler()
        scheduler.add("test_task", interval_seconds=60, handler=lambda: None)
        
        assert scheduler.disable("test_task") is True
        tasks = scheduler.list_tasks()
        assert tasks[0]["enabled"] is False
        
        assert scheduler.enable("test_task") is True
        tasks = scheduler.list_tasks()
        assert tasks[0]["enabled"] is True

    @pytest.mark.asyncio
    async def test_start_stop(self):
        """Test start/stop."""
        scheduler = SimpleScheduler()
        
        await scheduler.start()
        stats = scheduler.get_stats()
        assert stats["running"] is True
        
        await scheduler.stop()
        stats = scheduler.get_stats()
        assert stats["running"] is False

    @pytest.mark.asyncio
    async def test_execution(self):
        """Test task execution."""
        scheduler = SimpleScheduler()
        executed = []
        
        def task():
            executed.append(True)
        
        # Short interval for testing
        scheduler.add("quick_task", interval_seconds=1, handler=task)
        
        await scheduler.start()
        await asyncio.sleep(1.5)
        await scheduler.stop()
        
        assert len(executed) >= 1


# ============================================================================
# SimpleHeartbeat Tests (NOT YET IMPLEMENTED)
# ============================================================================

@pytest.mark.skip(reason="SimpleHeartbeat not yet implemented")
class TestSimpleHeartbeat:
    """Tests for SimpleHeartbeat."""

    @pytest.mark.asyncio
    async def test_start_stop(self):
        """Test start/stop."""
        heartbeat = SimpleHeartbeat()
        
        await heartbeat.start()
        stats = heartbeat.get_stats()
        assert stats["running"] is True
        
        await heartbeat.stop()
        stats = heartbeat.get_stats()
        assert stats["running"] is False

    @pytest.mark.asyncio
    async def test_callback(self):
        """Test callback."""
        heartbeat = SimpleHeartbeat(config=HeartbeatConfig(interval_seconds=1))
        received = []
        
        def callback(event):
            received.append(event.sequence)
        
        heartbeat.set_callback(callback)
        
        await heartbeat.start()
        await asyncio.sleep(1.5)
        await heartbeat.stop()
        
        assert len(received) >= 1

    @pytest.mark.asyncio
    async def test_manual_trigger(self):
        """Test manual trigger."""
        heartbeat = SimpleHeartbeat()
        
        event = await heartbeat.trigger()
        
        assert event.sequence == 1
        assert event.event_id is not None

    def test_stats(self):
        """Test statistics."""
        heartbeat = SimpleHeartbeat()
        
        stats = heartbeat.get_stats()
        assert "running" in stats
        assert "interval_seconds" in stats
        assert stats["interval_seconds"] == 60


# ============================================================================
# Integration Tests (NOT YET IMPLEMENTED)
# ============================================================================

@pytest.mark.skip(reason="Simplified components not yet implemented")
class TestSimplifiedComponentsIntegration:
    """Integration tests for simplified components."""

    @pytest.mark.asyncio
    async def test_event_bus_with_session(self):
        """Test EventBus with Session."""
        SingleUserSession._instance = None
        SingleUserSession._session = None
        
        bus = EventBus()
        session = SingleUserSession()
        
        # Register event listener that records activity
        async def on_activity(event_data):
            await session.record_activity()
        
        bus.on("user_activity", on_activity)
        
        # Emit event
        await bus.emit("user_activity", {"type": "message"})
        
        # Small delay for async handler
        await asyncio.sleep(0.1)
        
        # Check session was updated
        sess = await session.get()
        assert sess.message_count >= 1

    @pytest.mark.asyncio
    async def test_scheduler_with_task_queue(self):
        """Test Scheduler with TaskQueue."""
        scheduler = SimpleScheduler()
        queue = BackgroundTaskQueue()
        
        await queue.start()
        
        executed = []
        
        def scheduled_task():
            asyncio.create_task(queue.submit(lambda: executed.append(True)))
        
        # Schedule task every 2 seconds
        scheduler.add("queue_task", interval_seconds=2, handler=scheduled_task)
        
        await scheduler.start()
        await asyncio.sleep(2.5)
        await scheduler.stop()
        await queue.stop()
        
        assert len(executed) >= 1

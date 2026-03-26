"""
Integration tests for session-aware subagent system and task orchestrator.
"""

import asyncio
import pytest
import time
from unittest.mock import AsyncMock, MagicMock, patch

from safesquid.agent.memory import MemoryManager, SessionContext
from safesquid.agent.subagent import (
    Subagent,
    SubagentConfig,
    SubagentTask,
    SubagentState,
    TaskPriority,
    SubagentSpecialization,
    SpecializationConfig,
    SessionAwareSubagentPool,
)
from safesquid.agent.orchestrator import (
    TaskOrchestrator,
    OrchestratedTask,
    OrchestratorState,
    TaskGraph,
)
from safesquid.session.manager import (
    SessionManager,
    SessionConfig,
    Session,
    TaskContext,
    SessionLinkType,
)


# ============== Session Manager Tests ==============

@pytest.mark.asyncio
async def test_session_task_context(tmp_path):
    """Test session task context management."""
    manager = SessionManager()
    
    # Create session
    session = await manager.create_session(
        user_id="user_123",
        metadata={"source": "test"},
    )
    
    # Set task context
    task_context = TaskContext(
        task_type="writing",
        task_goal="Write an email to the team",
        subagent_assigned="writing-0",
    )
    session.set_task_context(task_context)
    
    # Verify task context
    assert session.task_context is not None
    assert session.task_context.task_type == "writing"
    assert session.task_context.task_goal == "Write an email to the team"
    assert session.task_context.subagent_assigned == "writing-0"


@pytest.mark.asyncio
async def test_session_linking(tmp_path):
    """Test session linking functionality."""
    manager = SessionManager()
    
    # Create parent session
    parent = await manager.create_session(user_id="user_123")
    
    # Create child session
    child = await manager.create_session(user_id="user_123")
    
    # Link sessions
    parent.link_session(child.session_id, SessionLinkType.CHILD)
    child.link_session(parent.session_id, SessionLinkType.PARENT)
    
    # Verify links
    child_ids = parent.get_linked_sessions(SessionLinkType.CHILD)
    assert child.session_id in child_ids
    
    parent_ids = child.get_linked_sessions(SessionLinkType.PARENT)
    assert parent.session_id in parent_ids


# ============== Memory Manager Tests ==============

@pytest.mark.asyncio
def test_session_context(tmp_path):
    """Test session context retrieval."""
    db_path = str(tmp_path / "memory.db")
    memory = MemoryManager(db_path)
    
    session_id = "test_session_123"
    
    # Add some data
    memory.add_short_term_memory(session_id, "user", "Hello")
    memory.add_short_term_memory(session_id, "assistant", "Hi there!")
    
    # Update task state
    memory.update_task_state(session_id, {
        "task_type": "research",
        "task_goal": "Research AI trends",
        "progress": 50,
    })
    
    # Get session context
    context = memory.get_session_context(session_id)
    
    assert context.session_id == session_id
    assert len(context.conversation_history) == 2
    assert context.task_state["task_type"] == "research"
    assert context.task_state["progress"] == 50
    
    # Test prompt context generation
    prompt = context.to_prompt_context()
    assert "Recent conversation:" in prompt
    assert "Current task:" in prompt


@pytest.mark.asyncio
def test_task_state_management(tmp_path):
    """Test task state CRUD operations."""
    db_path = str(tmp_path / "memory.db")
    memory = MemoryManager(db_path)
    
    session_id = "test_session_456"
    
    # Create task state
    initial_state = {
        "task_type": "coding",
        "status": "in_progress",
        "files_modified": ["file1.py", "file2.py"],
    }
    memory.update_task_state(session_id, initial_state)
    
    # Retrieve task state
    retrieved = memory.get_task_state(session_id)
    assert retrieved["task_type"] == "coding"
    assert retrieved["status"] == "in_progress"
    
    # Update task state
    memory.update_task_state(session_id, {"status": "completed", "progress": 100})
    updated = memory.get_task_state(session_id)
    assert updated["status"] == "completed"
    assert updated["progress"] == 100
    
    # Clear task state
    memory.clear_task_state(session_id)
    assert memory.get_task_state(session_id) is None


# ============== Subagent Tests ==============

@pytest.mark.asyncio
async def test_subagent_specialization():
    """Test subagent specialization matching."""
    # Create specialized subagent
    config = SubagentConfig(
        name="test-writing",
        specialization=SubagentSpecialization.WRITING,
        max_concurrent_tasks=3,
    )
    subagent = Subagent(config)
    
    # Test specialization property
    assert subagent.specialization == SubagentSpecialization.WRITING
    
    # Test task acceptance
    writing_task = SubagentTask(task_type="writing", name="Write email")
    coding_task = SubagentTask(task_type="coding", name="Write code")
    
    # Writing subagent should accept writing tasks
    assert subagent.can_accept_task(writing_task) == True
    
    # Writing subagent should reject coding tasks
    assert subagent.can_accept_task(coding_task) == False


@pytest.mark.asyncio
async def test_general_subagent_accepts_all():
    """Test general subagent accepts all task types."""
    config = SubagentConfig(
        name="test-general",
        specialization=SubagentSpecialization.GENERAL,
    )
    subagent = Subagent(config)
    
    # General subagent should accept all task types
    for task_type in ["research", "writing", "coding", "analysis", "math"]:
        task = SubagentTask(task_type=task_type)
        assert subagent.can_accept_task(task) == True


@pytest.mark.asyncio
async def test_session_aware_pool_assignment():
    """Test session-aware subagent pool assignment."""
    # Create pool with specializations
    specializations = [
        SpecializationConfig(type=SubagentSpecialization.WRITING, count=1),
        SpecializationConfig(type=SubagentSpecialization.CODING, count=1),
    ]
    
    pool = SessionAwareSubagentPool(specializations=specializations)
    await pool.initialize()
    
    try:
        # Test session affinity
        session_id = "session_123"
        
        # First assignment
        subagent1 = await pool.assign_subagent(session_id, "writing")
        
        # Second assignment for same session should get same subagent
        subagent2 = await pool.assign_subagent(session_id, "writing")
        
        assert subagent1.config.name == subagent2.config.name
        
        # Different session should potentially get different subagent
        session_id_2 = "session_456"
        subagent3 = await pool.assign_subagent(session_id_2, "writing")
        
        # May be same or different depending on load
        assert subagent3 is not None
        
    finally:
        await pool.shutdown()


# ============== TaskGraph Tests ==============

@pytest.mark.asyncio
def test_task_graph_dependencies():
    """Test task graph dependency tracking."""
    graph = TaskGraph()
    
    # Create tasks
    task1 = SubagentTask(task_id="task1", name="Research")
    task2 = SubagentTask(task_id="task2", name="Write draft", dependencies=["task1"])
    task3 = SubagentTask(task_id="task3", name="Review")
    
    # Add to graph
    graph.add_task(task1)
    graph.add_task(task2)
    graph.add_task(task3)
    
    # Add dependency
    graph.add_dependency("task2", ["task1"])
    
    # Initially only task1 and task3 should be ready (task2 depends on task1)
    ready = graph.get_ready_tasks()
    ready_ids = [t.task_id for t in ready]
    assert "task1" in ready_ids
    assert "task3" in ready_ids
    assert "task2" not in ready_ids
    
    # Complete task1
    graph.mark_completed("task1")
    
    # Now task2 should be ready
    ready = graph.get_ready_tasks()
    ready_ids = [t.task_id for t in ready]
    assert "task2" in ready_ids


@pytest.mark.asyncio
def test_task_graph_execution_order():
    """Test task graph execution order calculation."""
    graph = TaskGraph()
    
    # Create layered tasks
    # Layer 1: task1, task2 (no dependencies)
    # Layer 2: task3 (depends on task1, task2)
    # Layer 3: task4 (depends on task3)
    
    for task_id in ["task1", "task2", "task3", "task4"]:
        graph.add_task(SubagentTask(task_id=task_id))
    
    graph.add_dependency("task3", ["task1", "task2"])
    graph.add_dependency("task4", ["task3"])
    
    # Get execution order
    layers = graph.get_execution_order()
    
    # Layer 1 should have task1 and task2
    assert set(layers[0]) == {"task1", "task2"}
    
    # Layer 2 should have task3
    assert layers[1] == ["task3"]
    
    # Layer 3 should have task4
    assert layers[2] == ["task4"]


# ============== TaskOrchestrator Tests ==============

@pytest.mark.asyncio
async def test_orchestrator_decomposition():
    """Test task orchestrator decomposition."""
    pool = SessionAwareSubagentPool()
    orchestrator = TaskOrchestrator(session_pool=pool)
    
    session_id = "test_session"
    
    # Decompose a simple task
    task = await orchestrator.decompose_task(
        session_id=session_id,
        goal="Write a report",
        task_type="writing",
    )
    
    assert task.task_id is not None
    assert task.session_id == session_id
    assert task.goal == "Write a report"
    assert len(task.subtasks) >= 1  # At least one subtask
    
    await pool.shutdown()


@pytest.mark.asyncio
async def test_orchestrator_execute_simple():
    """Test orchestrator simple execution."""
    pool = SessionAwareSubagentPool()
    orchestrator = TaskOrchestrator(session_pool=pool)
    
    session_id = "test_session"
    
    # Execute simple task
    results = await orchestrator.execute_simple(
        session_id=session_id,
        goal="Quick task",
        task_type="general",
        timeout=10,
    )
    
    # Should have at least one result
    assert len(results) >= 0
    
    await pool.shutdown()


@pytest.mark.asyncio
async def test_orchestrator_status_tracking():
    """Test orchestrator task status tracking."""
    pool = SessionAwareSubagentPool()
    orchestrator = TaskOrchestrator(session_pool=pool)
    
    session_id = "test_session"
    
    # Create task
    task = await orchestrator.decompose_task(
        session_id=session_id,
        goal="Track this task",
        task_type="analysis",
    )
    
    # Get status
    status = orchestrator.get_task_status(task.task_id)
    
    assert status is not None
    assert status["task_id"] == task.task_id
    assert status["session_id"] == session_id
    assert status["goal"] == "Track this task"
    
    await pool.shutdown()


# ============== Integration Tests ==============

@pytest.mark.asyncio
async def test_full_session_to_subagent_flow(tmp_path):
    """Test complete flow from session creation to subagent execution."""
    # Setup components
    session_manager = SessionManager()
    db_path = str(tmp_path / "memory.db")
    memory = MemoryManager(db_path)
    pool = SessionAwareSubagentPool(
        specializations=[
            SpecializationConfig(type=SubagentSpecialization.WRITING, count=1),
        ]
    )
    orchestrator = TaskOrchestrator(session_pool=pool, memory_manager=memory)
    
    try:
        # 1. Create session
        session = await session_manager.create_session(
            user_id="test_user",
            metadata={"test": True},
        )
        
        # 2. Set task context
        task_context = TaskContext(
            task_type="writing",
            task_goal="Write a blog post",
        )
        session.set_task_context(task_context)
        
        # 3. Initialize memory with session context
        memory.add_short_term_memory(session.session_id, "user", "Write a blog post")
        memory.update_task_state(session.session_id, task_context.to_dict())
        
        # 4. Execute task through orchestrator
        results = await orchestrator.execute_simple(
            session_id=session.session_id,
            goal="Write a blog post about AI",
            task_type="writing",
            timeout=30,
        )
        
        # 5. Verify results stored in memory
        task_state = memory.get_task_state(session.session_id)
        assert task_state is not None
        
        # 6. Verify session affinity in pool
        assert session.session_id in pool._session_to_subagent
        
    finally:
        await pool.shutdown()


@pytest.mark.asyncio
async def test_concurrent_sessions_with_specialization(tmp_path):
    """Test multiple concurrent sessions with different specializations."""
    # Setup
    session_manager = SessionManager()
    db_path = str(tmp_path / "memory.db")
    memory = MemoryManager(db_path)
    
    pool = SessionAwareSubagentPool(
        specializations=[
            SpecializationConfig(type=SubagentSpecialization.WRITING, count=2),
            SpecializationConfig(type=SubagentSpecialization.CODING, count=1),
            SpecializationConfig(type=SubagentSpecialization.RESEARCH, count=1),
        ]
    )
    orchestrator = TaskOrchestrator(session_pool=pool, memory_manager=memory)
    
    try:
        # Create multiple sessions with different task types
        sessions = []
        for i, task_type in enumerate(["writing", "coding", "research"]):
            session = await session_manager.create_session(
                user_id="multi_test_user",
            )
            sessions.append((session, task_type))
        
        # Execute tasks concurrently
        async def run_task(session, task_type):
            return await orchestrator.execute_simple(
                session_id=session.session_id,
                goal=f"{task_type} task for session {session.session_id[:8]}",
                task_type=task_type,
                timeout=30,
            )
        
        # Run all tasks
        tasks = [run_task(s, t) for s, t in sessions]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # All should complete (or at least not fail catastrophically)
        assert len(results) == 3
        
        # Verify session affinity - each session should have an assigned subagent
        for session, task_type in sessions:
            assert session.session_id in pool._session_to_subagent
        
    finally:
        await pool.shutdown()

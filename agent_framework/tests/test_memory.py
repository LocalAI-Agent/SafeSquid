"""
Tests for Memory System.
"""

import pytest

from agent_framework.agent.memory import (
    MemoryMessage,
    VectorDocument,
    ShortTermMemory,
    LongTermMemory,
    HybridMemory,
)


class TestMemoryMessage:
    """Tests for MemoryMessage."""

    def test_create_message(self):
        """Test creating a memory message."""
        msg = MemoryMessage(
            role="user",
            content="Hello",
            session_id="test-session",
        )
        assert msg.role == "user"
        assert msg.content == "Hello"
        assert msg.session_id == "test-session"

    def test_to_dict(self):
        """Test message to dictionary."""
        msg = MemoryMessage(
            role="assistant",
            content="Hi there",
            session_id="test-session",
        )
        data = msg.to_dict()
        assert data["role"] == "assistant"
        assert data["content"] == "Hi there"
        assert "timestamp" in data

    def test_from_dict(self):
        """Test message from dictionary."""
        data = {
            "role": "user",
            "content": "Test",
            "timestamp": "2024-01-01T00:00:00",
            "session_id": "test",
        }
        msg = MemoryMessage.from_dict(data)
        assert msg.role == "user"
        assert msg.content == "Test"


class TestVectorDocument:
    """Tests for VectorDocument."""

    def test_create_document(self):
        """Test creating a vector document."""
        doc = VectorDocument(
            content="Test content",
            embedding=[0.1, 0.2, 0.3],
            metadata={"source": "test"},
        )
        assert doc.content == "Test content"
        assert len(doc.embedding) == 3
        assert doc.metadata["source"] == "test"


class TestShortTermMemory:
    """Tests for ShortTermMemory (Redis)."""

    @pytest.fixture
    def memory(self):
        """Create short-term memory instance."""
        return ShortTermMemory(redis_url="redis://localhost:6379")

    @pytest.mark.asyncio
    async def test_add_and_get_message(self, memory):
        """Test adding and retrieving messages."""
        try:
            await memory.connect()
        except Exception:
            pytest.skip("Redis not available")

        session_id = "test-session"
        msg = MemoryMessage(
            role="user",
            content="Hello",
            session_id=session_id,
        )

        await memory.add_message(session_id, msg)
        messages = await memory.get_messages(session_id)

        assert len(messages) >= 1
        assert messages[-1].content == "Hello"

        await memory.clear_session(session_id)

    @pytest.mark.asyncio
    async def test_clear_session(self, memory):
        """Test clearing a session."""
        try:
            await memory.connect()
        except Exception:
            pytest.skip("Redis not available")

        session_id = "test-clear-session"
        msg = MemoryMessage(
            role="user",
            content="Test",
            session_id=session_id,
        )

        await memory.add_message(session_id, msg)
        await memory.clear_session(session_id)

        messages = await memory.get_messages(session_id)
        assert len(messages) == 0


class TestLongTermMemory:
    """Tests for LongTermMemory (Milvus)."""

    @pytest.fixture
    def memory(self):
        """Create long-term memory instance."""
        return LongTermMemory(milvus_uri="http://localhost:19530")

    @pytest.mark.asyncio
    async def test_store_and_search(self, memory):
        """Test storing and searching documents."""
        try:
            await memory.connect()
        except Exception:
            pytest.skip("Milvus not available")

        # Store document
        doc_id = await memory.store(
            content="The capital of France is Paris",
            metadata={"topic": "geography"},
        )

        # Search
        results = await memory.search("What is the capital of France?")

        assert len(results) >= 1
        assert "Paris" in results[0].content

        # Cleanup
        await memory.delete(doc_id)


class TestHybridMemory:
    """Tests for HybridMemory."""

    @pytest.fixture
    def memory(self):
        """Create hybrid memory instance."""
        return HybridMemory(
            short_term=ShortTermMemory(redis_url="redis://localhost:6379"),
            long_term=LongTermMemory(milvus_uri="http://localhost:19530"),
        )

    @pytest.mark.asyncio
    async def test_add_conversation(self, memory):
        """Test adding conversation."""
        try:
            await memory.connect()
        except Exception:
            pytest.skip("Memory backends not available")

        session_id = "test-hybrid"
        await memory.add_conversation(
            session_id=session_id,
            user_input="Hello",
            assistant_response="Hi there!",
        )

        context = await memory.get_context(session_id)
        assert len(context) >= 2

        await memory.clear_session(session_id)

    @pytest.mark.asyncio
    async def test_auto_store_to_long_term(self):
        """Test auto-storage to long-term memory."""
        memory = HybridMemory(
            short_term=ShortTermMemory(redis_url="redis://localhost:6379"),
            long_term=LongTermMemory(milvus_uri="http://localhost:19530"),
            auto_store_to_long_term=True,
            long_term_threshold=4,  # Small threshold for testing
        )

        try:
            await memory.connect()
        except Exception:
            pytest.skip("Memory backends not available")

        session_id = "test-auto-store"

        # Add multiple conversations to trigger auto-store
        for i in range(3):
            await memory.add_conversation(
                session_id=session_id,
                user_input=f"Question {i}",
                assistant_response=f"Answer {i}",
            )

        # Should have triggered auto-store after threshold
        await memory.clear_session(session_id)

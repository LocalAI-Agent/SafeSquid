"""
Cloud Agent Loop Test

Tests for:
- Agent loop with cloud LLM providers
- ReAct reasoning pattern
- Tool execution integration
- Memory management
- Streaming responses
"""

import pytest
import asyncio
from typing import Dict, Any
from unittest.mock import AsyncMock, MagicMock, patch

from safesquid.agent import (
    AgentLoop,
    StreamingAgentLoop,
    MemoryManager,
    SessionAwareSubagentPool,
)
from safesquid.processor import Sanitizer, PlaceholderMapper, ToolExecutor
from safesquid.core.stream import StreamEvent, StreamEventType


# Mock LLM provider for testing
class MockLLMProvider:
    """Mock LLM provider for testing."""
    
    def __init__(self, responses=None):
        self.responses = responses or []
        self.call_count = 0
    
    async def chat(self, messages, **kwargs):
        """Mock chat completion."""
        self.call_count += 1
        if self.responses:
            return self.responses[min(self.call_count - 1, len(self.responses) - 1)]
        return "This is a mock response"
    
    async def chat_stream(self, messages, **kwargs):
        """Mock streaming chat."""
        response = await self.chat(messages, **kwargs)
        for token in response.split():
            yield token + " "


class TestAgentLoop:
    """Test standard agent loop."""
    
    @pytest.fixture
    def memory_manager(self, tmp_path):
        """Create memory manager with isolated database."""
        # Use unique database file per test to avoid locking
        import time
        db_path = tmp_path / f"test_memory_{int(time.time() * 1000)}.db"
        return MemoryManager(str(db_path))
    
    @pytest.fixture
    def mock_tool_executor(self):
        """Create mock tool executor."""
        executor = MagicMock(spec=ToolExecutor)
        executor.execute = AsyncMock(return_value="Tool execution result")
        executor.get_tools = MagicMock(return_value=["search", "calculator"])
        return executor
    
    @pytest.fixture
    def agent_loop(self, memory_manager, mock_tool_executor):
        """Create agent loop with mock provider."""
        mock_provider = MockLLMProvider()
        
        return AgentLoop(
            llm_provider=mock_provider.chat,
            memory_manager=memory_manager,
            tool_executor=mock_tool_executor,
            max_iterations=5,
        )
    
    def test_agent_loop_initialization(self, agent_loop):
        """Test agent loop initialization."""
        assert agent_loop.max_iterations == 5
        assert agent_loop.memory_manager is not None
        assert agent_loop.tool_executor is not None
    
    @pytest.mark.asyncio
    async def test_agent_loop_simple_query(self, agent_loop):
        """Test agent loop with simple query."""
        response = await agent_loop.run(
            user_input="Hello, how are you?",
            session_id="test_session_1"
        )
        
        assert response is not None
        assert len(response) > 0
    
    @pytest.mark.asyncio
    async def test_agent_loop_with_context(self, agent_loop):
        """Test agent loop with additional context."""
        response = await agent_loop.run(
            user_input="What is my name?",
            session_id="test_session_2",
            context={"user_name": "Alice"}
        )
        
        assert response is not None
    
    @pytest.mark.asyncio
    async def test_agent_loop_memory_integration(self, agent_loop, memory_manager):
        """Test agent loop memory integration."""
        session_id = "test_memory_session"
        
        # First interaction
        await agent_loop.run(
            user_input="My name is Bob",
            session_id=session_id
        )
        
        # Check memory was saved
        messages = memory_manager.get_short_term_memory(session_id, limit=10)
        assert len(messages) > 0
    
    @pytest.mark.asyncio
    async def test_agent_loop_multi_turn(self, agent_loop):
        """Test multi-turn conversation."""
        session_id = "multi_turn_session"
        
        # Turn 1
        response1 = await agent_loop.run(
            user_input="I like apples",
            session_id=session_id
        )
        assert response1 is not None
        
        # Turn 2
        response2 = await agent_loop.run(
            user_input="What do I like?",
            session_id=session_id
        )
        assert response2 is not None


class TestStreamingAgentLoop:
    """Test streaming agent loop."""
    
    @pytest.fixture
    def memory_manager(self, tmp_path):
        """Create memory manager with isolated database for streaming tests."""
        import time
        db_path = tmp_path / f"test_stream_memory_{int(time.time() * 1000)}.db"
        return MemoryManager(str(db_path))
    
    @pytest.fixture
    def mock_tool_executor(self):
        """Create mock tool executor."""
        executor = MagicMock(spec=ToolExecutor)
        executor.execute = AsyncMock(return_value="Search result: sunny, 25°C")
        executor.get_tools = MagicMock(return_value=["weather_search"])
        return executor
    
    @pytest.fixture
    def streaming_loop(self, memory_manager, mock_tool_executor):
        """Create streaming agent loop."""
        mock_provider = MockLLMProvider()
        
        return StreamingAgentLoop(
            llm_provider=mock_provider,
            memory_manager=memory_manager,
            tool_executor=mock_tool_executor,
            max_iterations=5,
        )
    
    @pytest.mark.asyncio
    async def test_streaming_response(self, streaming_loop):
        """Test streaming response events."""
        events = []
        
        async for event in streaming_loop.run_stream(
            user_input="Hello",
            session_id="stream_test_1"
        ):
            events.append(event)
        
        # Should have at least some events
        assert len(events) > 0
        
        # Check event types
        event_types = [e.type for e in events]
        print(f"\nEvent types: {event_types}")
    
    @pytest.mark.asyncio
    async def test_streaming_with_tool_call(self, streaming_loop):
        """Test streaming with tool call simulation."""
        events = []
        
        async for event in streaming_loop.run_stream(
            user_input="What's the weather?",
            session_id="stream_test_2"
        ):
            events.append(event)
        
        print(f"\nTotal events: {len(events)}")
        for event in events:
            print(f"  - {event.type.value}: {event.data if event.visible else '[HIDDEN]'}")
    
    @pytest.mark.asyncio
    async def test_streaming_event_visibility(self, streaming_loop):
        """Test event visibility filtering."""
        visible_events = []
        hidden_events = []
        
        async for event in streaming_loop.run_stream(
            user_input="Test query",
            session_id="stream_test_3"
        ):
            if event.visible:
                visible_events.append(event)
            else:
                hidden_events.append(event)
        
        print(f"\nVisible events: {len(visible_events)}")
        print(f"Hidden events: {len(hidden_events)}")
        
        # Should have visible events
        assert len(visible_events) > 0


class TestCloudProviderIntegration:
    """Test cloud provider integration."""
    
    @pytest.fixture
    def test_config(self, tmp_path):
        """Create test configuration."""
        config_file = tmp_path / "config.json"
        config = {
            "providers": {
                "openai": {
                    "apiKey": "test-key",
                    "apiBase": "https://api.openai.com/v1"
                },
                "zhipu": {
                    "apiKey": "test-zhipu-key"
                }
            },
            "reasoning": {
                "model": "openai",
                "model_name": "gpt-3.5-turbo"
            }
        }
        
        import json
        with open(config_file, 'w') as f:
            json.dump(config, f)
        
        return config_file
    
    def test_provider_config_loading(self, test_config):
        """Test provider configuration loading."""
        from safesquid.config import ConfigManager
        
        config = ConfigManager(str(test_config))
        
        assert config.get("providers.openai.apiBase") == "https://api.openai.com/v1"
        assert config.get("reasoning.model") == "openai"
    
    @pytest.mark.asyncio
    async def test_openai_provider(self):
        """Test OpenAI provider (skipped without API key)."""
        import os
        api_key = os.environ.get("OPENAI_API_KEY")
        
        if not api_key or api_key == "your-api-key":
            pytest.skip("OPENAI_API_KEY not set")
        
        from safesquid.providers import OpenAIProvider
        
        provider = OpenAIProvider(
            api_key=api_key,
            base_url="https://api.openai.com/v1",
            model_name="gpt-3.5-turbo"
        )
        
        try:
            response = await provider.chat([
                {"role": "user", "content": "Say hello"}
            ])
            assert response is not None
            print(f"\nOpenAI Response: {response}")
        except Exception as e:
            pytest.skip(f"OpenAI API error: {e}")


class TestFullPipeline:
    """Test complete pipeline with sanitization and agent loop."""
    
    @pytest.fixture
    def full_pipeline(self, tmp_path):
        """Create full pipeline components."""
        import time
        # Components
        sanitizer = Sanitizer(mode="ner")
        mapper = PlaceholderMapper()
        # Use unique database per test
        memory_manager = MemoryManager(str(tmp_path / f"pipeline_memory_{int(time.time() * 1000)}.db"))
        
        # Mock tool executor
        tool_executor = MagicMock(spec=ToolExecutor)
        tool_executor.execute = AsyncMock(return_value="Result")
        tool_executor.get_tools = MagicMock(return_value=["search"])
        
        # Mock LLM
        mock_provider = MockLLMProvider()
        
        # Agent loop
        agent_loop = AgentLoop(
            llm_provider=mock_provider.chat,
            memory_manager=memory_manager,
            tool_executor=tool_executor,
        )
        
        return {
            "sanitizer": sanitizer,
            "mapper": mapper,
            "memory": memory_manager,
            "agent": agent_loop,
        }
    
    def test_sanitization_before_agent(self, full_pipeline):
        """Test sanitization before sending to agent."""
        # User input with sensitive data
        user_input = "请给 test@example.com 发邮件"
        
        # Sanitize
        sanitized, mapping = full_pipeline["sanitizer"].sanitize(user_input)
        
        print(f"\nOriginal: {user_input}")
        print(f"Sanitized: {sanitized}")
        print(f"Mapping: {mapping}")
        
        # Should be sanitized
        assert "test@example.com" not in sanitized or len(mapping) > 0
    
    @pytest.mark.asyncio
    async def test_full_pipeline_execution(self, full_pipeline):
        """Test complete pipeline execution."""
        session_id = "pipeline_test"
        
        # Step 1: Sanitize input
        user_input = "联系 alice@company.com 讨论项目"
        sanitized, mapping = full_pipeline["sanitizer"].sanitize(user_input)
        
        # Step 2: Store mappings
        for placeholder, info in mapping.items():
            full_pipeline["mapper"].add_mapping(
                session_id, placeholder, info["value"], info["category"]
            )
        
        # Step 3: Run agent loop
        response = await full_pipeline["agent"].run(
            user_input=sanitized,
            session_id=session_id
        )
        
        # Step 4: Restore placeholders in response
        restored_response = full_pipeline["mapper"].restore_placeholders(
            session_id, response
        )
        
        print(f"\nPipeline Execution:")
        print(f"Input:  {user_input}")
        print(f"Sanitized: {sanitized}")
        print(f"Response: {response}")
        print(f"Restored: {restored_response}")
        
        assert response is not None


class TestSubagentIntegration:
    """Test subagent integration with agent loop."""
    
    @pytest.fixture
    def subagent_pool(self):
        """Create subagent pool."""
        return SessionAwareSubagentPool(
            auto_scale=True,
            min_instances_per_type=1,
            cache_enabled=True,
        )
    
    @pytest.mark.asyncio
    async def test_subagent_task_execution(self, subagent_pool):
        """Test subagent task execution."""
        result = await subagent_pool.execute_task(
            session_id="subagent_test",
            task_type="general",
            name="test_task",
            input_data={"key": "value"},
            timeout=10,
        )
        
        assert result is not None
        print(f"\nSubagent Result: {result}")
    
    @pytest.mark.asyncio
    async def test_subagent_caching(self, subagent_pool):
        """Test subagent result caching."""
        # First call
        result1 = await subagent_pool.execute_task(
            session_id="cache_test",
            task_type="general",
            name="cached_task",
            input_data={"query": "test"},
        )
        
        # Second call with same params (should use cache)
        result2 = await subagent_pool.execute_task(
            session_id="cache_test",
            task_type="general",
            name="cached_task",
            input_data={"query": "test"},
        )
        
        # Results should be same (from cache)
        assert result1 == result2
        
        # Check cache stats
        stats = subagent_pool.get_stats()
        print(f"\nCache Stats: {stats['cache']}")
    
    @pytest.mark.asyncio
    async def test_subagent_specialization(self, subagent_pool):
        """Test subagent specialization assignment."""
        # Assign research task
        subagent = await subagent_pool.assign_subagent("session1", "research")
        
        assert subagent is not None
        print(f"\nAssigned subagent: {subagent.config.name}")
        print(f"Specialization: {subagent.specialization}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

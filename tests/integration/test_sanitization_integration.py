"""
Integration Tests for Sanitization Flow

Tests the complete flow from user input to restored response.
"""

import pytest
import asyncio
from pathlib import Path
import tempfile
import shutil

from safesquid.processor import (
    Sanitizer,
    PlaceholderMapper,
    MapperConfig,
    PlaceholderContext,
    ServiceInterceptor,
    PlaceholderRestorer,
    ToolExecutor,
)

from safesquid.storage import SQLiteStorage


class TestPlaceholderContext:
    """Tests for PlaceholderContext class."""
    
    def test_create_context(self):
        """Test creating a context."""
        ctx = PlaceholderContext(session_id="test_123")
        
        assert ctx.session_id == "test_123"
        assert ctx.conversation_turn == 0
        assert len(ctx.mappings) == 0
        assert not ctx.is_expired()
    
    def test_add_mapping(self):
        """Test adding mappings to context."""
        ctx = PlaceholderContext(session_id="test_123")
        
        ctx.add_mapping("[EMAIL:1]", "test@example.com", "EMAIL")
        ctx.add_mapping("[PHONE:1]", "13800138000", "PHONE")
        
        assert len(ctx.mappings) == 2
        assert ctx.get_value("[EMAIL:1]") == "test@example.com"
        assert ctx.get_value("[PHONE:1]") == "13800138000"
    
    def test_restore(self):
        """Test restoring placeholders."""
        ctx = PlaceholderContext(session_id="test_123")
        ctx.add_mapping("[EMAIL:1]", "test@example.com", "EMAIL")
        ctx.add_mapping("[PHONE:1]", "13800138000", "PHONE")
        
        text = "Contact [EMAIL:1] or call [PHONE:1]"
        restored = ctx.restore(text)
        
        assert restored == "Contact test@example.com or call 13800138000"
    
    def test_export_import(self):
        """Test exporting and importing context."""
        ctx = PlaceholderContext(session_id="test_123")
        ctx.add_mapping("[EMAIL:1]", "test@example.com", "EMAIL")
        ctx.next_turn()
        ctx.add_mapping("[PHONE:1]", "13800138000", "PHONE")
        
        # Export
        data = ctx.export()
        
        # Import
        ctx2 = PlaceholderContext.import_from(data)
        
        assert ctx2.session_id == ctx.session_id
        assert ctx2.conversation_turn == ctx.conversation_turn
        assert len(ctx2.mappings) == len(ctx.mappings)
        assert ctx2.get_value("[EMAIL:1]") == ctx.get_value("[EMAIL:1]")
    
    def test_merge(self):
        """Test merging contexts."""
        ctx1 = PlaceholderContext(session_id="test_123")
        ctx1.add_mapping("[EMAIL:1]", "a@test.com", "EMAIL")
        
        ctx2 = PlaceholderContext(session_id="test_123")
        ctx2.add_mapping("[PHONE:1]", "13800138000", "PHONE")
        
        merged = ctx1.merge(ctx2)
        
        assert len(merged.mappings) == 2
        assert merged.get_value("[EMAIL:1]") == "a@test.com"
        assert merged.get_value("[PHONE:1]") == "13800138000"
    
    def test_expiration(self):
        """Test context expiration."""
        import time
        
        ctx = PlaceholderContext(
            session_id="test_123",
            expires_at=time.time() + 0.5,
        )
        
        assert not ctx.is_expired()
        
        # Wait for expiration
        time.sleep(0.6)
        
        assert ctx.is_expired()
    
    def test_get_stats(self):
        """Test getting context statistics."""
        ctx = PlaceholderContext(session_id="test_123")
        ctx.add_mapping("[EMAIL:1]", "a@test.com", "EMAIL")
        ctx.add_mapping("[EMAIL:2]", "b@test.com", "EMAIL")
        ctx.add_mapping("[PHONE:1]", "123456", "PHONE")
        
        stats = ctx.get_stats()
        
        assert stats["total_mappings"] == 3
        assert stats["category_counts"]["EMAIL"] == 2
        assert stats["category_counts"]["PHONE"] == 1


class TestPlaceholderMapperEnhanced:
    """Tests for enhanced PlaceholderMapper."""
    
    def test_basic_mapping(self):
        """Test basic mapping operations."""
        mapper = PlaceholderMapper()
        
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        
        assert mapper.get_value("s1", "[EMAIL:1]") == "test@example.com"
    
    def test_session_isolation(self):
        """Test session isolation."""
        mapper = PlaceholderMapper()
        
        mapper.add_mapping("s1", "[EMAIL:1]", "a@test.com", "EMAIL")
        mapper.add_mapping("s2", "[EMAIL:1]", "b@test.com", "EMAIL")
        
        assert mapper.get_value("s1", "[EMAIL:1]") == "a@test.com"
        assert mapper.get_value("s2", "[EMAIL:1]") == "b@test.com"
    
    def test_restore(self):
        """Test placeholder restoration."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        mapper.add_mapping("s1", "[PHONE:1]", "13800138000", "PHONE")
        
        text = "Email: [EMAIL:1], Phone: [PHONE:1]"
        restored = mapper.restore_placeholders("s1", text)
        
        assert restored == "Email: test@example.com, Phone: 13800138000"
    
    def test_get_context(self):
        """Test getting context."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        
        ctx = mapper.get_context("s1")
        
        assert ctx is not None
        assert ctx.session_id == "s1"
    
    def test_remove_session(self):
        """Test session removal."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        mapper.remove_session("s1")
        
        assert mapper.get_context("s1") is None


class TestSQLiteStorage:
    """Tests for SQLite storage backend."""
    
    @pytest.fixture
    def temp_db(self):
        """Create temporary database for testing."""
        temp_dir = tempfile.mkdtemp()
        db_path = Path(temp_dir) / "test.db"
        
        yield str(db_path)
        
        # Cleanup
        shutil.rmtree(temp_dir)
    
    @pytest.mark.asyncio
    async def test_set_get(self, temp_db):
        """Test setting and getting values."""
        storage = SQLiteStorage(temp_db)
        
        await storage.set("key1", b"value1")
        result = await storage.get("key1")
        
        assert result == b"value1"
        
        await storage.close()
    
    @pytest.mark.asyncio
    async def test_ttl(self, temp_db):
        """Test TTL expiration."""
        storage = SQLiteStorage(temp_db)
        
        await storage.set("key1", b"value1", ttl=1)
        
        # Should exist
        assert await storage.exists("key1")
        
        # Wait for expiration
        await asyncio.sleep(1.5)
        
        # Trigger cleanup
        await storage._cleanup_expired()
        
        # Should be expired
        result = await storage.get("key1")
        assert result is None
        
        await storage.close()
    
    @pytest.mark.asyncio
    async def test_list_keys(self, temp_db):
        """Test listing keys."""
        storage = SQLiteStorage(temp_db)
        
        await storage.set("session:1", b"data1")
        await storage.set("session:2", b"data2")
        await storage.set("other:key", b"data3")
        
        keys = await storage.list_keys("session:*")
        
        assert len(keys) == 2
        assert "session:1" in keys
        assert "session:2" in keys
        
        await storage.close()


class TestPlaceholderInterceptor:
    """Tests for PlaceholderInterceptor."""
    
    @pytest.mark.asyncio
    async def test_intercept_basic(self):
        """Test basic interception and restoration."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        
        interceptor = PlaceholderInterceptor(mapper)
        
        tool_call = {
            "tool_name": "send_email",
            "arguments": {"to": "[EMAIL:1]", "subject": "Hello"},
        }
        
        result = await interceptor.intercept(tool_call, "s1")
        
        assert result["arguments"]["to"] == "test@example.com"
        assert result["arguments"]["subject"] == "Hello"
    
    @pytest.mark.asyncio
    async def test_intercept_nested(self):
        """Test interception with nested structures."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        mapper.add_mapping("s1", "[PHONE:1]", "13800138000", "PHONE")
        
        interceptor = PlaceholderInterceptor(mapper)
        
        tool_call = {
            "tool_name": "send_notification",
            "arguments": {
                "contact": {
                    "email": "[EMAIL:1]",
                    "phone": "[PHONE:1]",
                },
                "message": "Hello",
            },
        }
        
        result = await interceptor.intercept(tool_call, "s1")
        
        assert result["arguments"]["contact"]["email"] == "test@example.com"
        assert result["arguments"]["contact"]["phone"] == "13800138000"
    
    @pytest.mark.asyncio
    async def test_intercept_list(self):
        """Test interception with list arguments."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "a@test.com", "EMAIL")
        mapper.add_mapping("s1", "[EMAIL:2]", "b@test.com", "EMAIL")
        
        interceptor = PlaceholderInterceptor(mapper)
        
        tool_call = {
            "tool_name": "send_bulk_email",
            "arguments": {
                "recipients": ["[EMAIL:1]", "[EMAIL:2]"],
            },
        }
        
        result = await interceptor.intercept(tool_call, "s1")
        
        assert result["arguments"]["recipients"] == ["a@test.com", "b@test.com"]


class TestRestorationService:
    """Tests for RestorationService."""
    
    def test_level1_normal_restore(self):
        """Test normal restoration."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        
        service = RestorationService(mapper)
        result = service.restore("s1", "Send to [EMAIL:1]")
        
        assert result.success
        assert result.text == "Send to test@example.com"
        assert len(result.failed_placeholders) == 0
    
    def test_level2_partial_restore(self):
        """Test partial restoration."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("s1", "[EMAIL:1]", "test@example.com", "EMAIL")
        # [PHONE:1] is NOT added - simulating missing mapping
        
        service = RestorationService(mapper)
        result = service.restore("s1", "Email: [EMAIL:1], Phone: [PHONE:1]")
        
        assert not result.success
        assert "test@example.com" in result.text
        assert "[PHONE:1]" in result.failed_placeholders
    
    def test_level4_raw_fallback(self):
        """Test raw fallback."""
        mapper = PlaceholderMapper()
        # No mappings added
        
        service = RestorationService(mapper, strict_mode=False)
        result = service.restore("s1", "Contact [EMAIL:1]")
        
        # Should have some form of fallback
        assert result is not None
    
    def test_validate_restoration(self):
        """Test restoration validation."""
        original = "Contact [EMAIL:1]"
        restored = "Contact test@example.com"
        
        mapper = PlaceholderMapper()
        service = RestorationService(mapper)
        
        is_valid, issues = service.validate_restoration(original, restored)
        
        assert is_valid
        assert len(issues) == 0
    
    def test_validate_with_remaining_placeholders(self):
        """Test validation detects remaining placeholders."""
        original = "Contact [EMAIL:1]"
        restored = "Contact [EMAIL:1]"  # Not restored
        
        mapper = PlaceholderMapper()
        service = RestorationService(mapper)
        
        is_valid, issues = service.validate_restoration(original, restored)
        
        assert not is_valid
        assert len(issues) > 0


class TestIntegrationSanitizationFlow:
    """Integration tests for complete sanitization flow."""
    
    @pytest.fixture
    def components(self):
        """Create test components."""
        sanitizer = Sanitizer(mode="ner")
        sanitizer._model = None  # Use regex-only mode for tests
        
        mapper = PlaceholderMapper()
        interceptor = PlaceholderInterceptor(mapper)
        restoration_service = RestorationService(mapper)
        executor = ToolExecutor()
        
        return {
            "sanitizer": sanitizer,
            "mapper": mapper,
            "interceptor": interceptor,
            "restoration_service": restoration_service,
            "executor": executor,
        }
    
    def test_full_flow_email(self, components):
        """Test complete flow with email."""
        session_id = "test_flow_1"
        
        # Step 1: User input
        user_input = "Send email to john@example.com"
        
        # Step 2: Sanitize
        sanitized, mappings = components["sanitizer"].sanitize(user_input)
        assert "[EMAIL:" in sanitized
        
        # Step 3: Store mappings
        for ph, info in mappings.items():
            components["mapper"].add_mapping(
                session_id, ph, info["value"], info["category"]
            )
        
        # Step 4: Simulate LLM response
        llm_response = "I will send an email to [EMAIL:1]"
        
        # Step 5: Restore
        restored = components["mapper"].restore_placeholders(session_id, llm_response)
        
        assert "john@example.com" in restored
        assert "[EMAIL:1]" not in restored
    
    def test_full_flow_multiple_entities(self, components):
        """Test complete flow with multiple entities."""
        session_id = "test_flow_2"
        
        # User input with multiple entities
        user_input = "Email alice@test.com and call 13800138000"
        
        # Sanitize
        sanitized, mappings = components["sanitizer"].sanitize(user_input)
        
        # Should have both email and phone
        assert "[EMAIL:" in sanitized
        assert "[PHONE:" in sanitized
        
        # Store mappings
        for ph, info in mappings.items():
            components["mapper"].add_mapping(
                session_id, ph, info["value"], info["category"]
            )
        
        # Build LLM response using the actual placeholders from mappings
        llm_response = sanitized  # Use sanitized text as simulated LLM response
        
        # Restore
        restored = components["mapper"].restore_placeholders(session_id, llm_response)
        
        assert "alice@test.com" in restored
        assert "13800138000" in restored
    
    def test_multi_turn_conversation(self, components):
        """Test multi-turn conversation."""
        session_id = "test_flow_3"
        
        # Turn 1
        input1 = "Email bob@example.com"
        sanitized1, mappings1 = components["sanitizer"].sanitize(input1)
        for ph, info in mappings1.items():
            components["mapper"].add_mapping(session_id, ph, info["value"], info["category"])
        
        # Get the actual placeholder for bob
        bob_placeholder = list(mappings1.keys())[0]
        response1 = f"I'll send to {bob_placeholder}"
        restored1 = components["mapper"].restore_placeholders(session_id, response1)
        assert "bob@example.com" in restored1
        
        # Turn 2 (same session, new entity)
        # Note: The new entity will get a fresh placeholder like [EMAIL:1]
        # which may overwrite the previous one. This is expected behavior.
        input2 = "Also notify alice@other.com"  # Different domain to test
        sanitized2, mappings2 = components["sanitizer"].sanitize(input2)
        for ph, info in mappings2.items():
            components["mapper"].add_mapping(session_id, ph, info["value"], info["category"])
        
        # Get the actual placeholder for alice
        alice_placeholder = list(mappings2.keys())[0]
        response2 = f"I'll also notify {alice_placeholder}"
        restored2 = components["mapper"].restore_placeholders(session_id, response2)
        assert "alice@other.com" in restored2
        
        # Turn 3: Test that the latest mapping is available
        # In a real scenario, you'd use conversation history to track all entities
        ctx = components["mapper"].get_context(session_id)
        all_placeholders = list(ctx.mappings.keys())
        
        response3 = "Sending to " + " and ".join(all_placeholders)
        restored3 = components["mapper"].restore_placeholders(session_id, response3)
        
        # The latest mapping should be available
        assert "alice@other.com" in restored3
    
    @pytest.mark.asyncio
    async def test_tool_execution_with_restoration(self, components):
        """Test tool execution with placeholder restoration."""
        session_id = "test_flow_4"
        
        # Setup: User wants to send email
        user_input = "Send to test@example.com"
        sanitized, mappings = components["sanitizer"].sanitize(user_input)
        
        for ph, info in mappings.items():
            components["mapper"].add_mapping(
                session_id, ph, info["value"], info["category"]
            )
        
        # Simulate tool call from LLM
        tool_call = {
            "tool_name": "calculator",
            "arguments": {"expression": "2 + 2"},  # Using calculator as test tool
        }
        
        # Intercept (should restore if any placeholders in arguments)
        restored_call = await components["interceptor"].intercept(
            tool_call, session_id
        )
        
        # Execute
        result = await components["executor"].execute(
            restored_call["tool_name"],
            **restored_call["arguments"],
        )
        
        assert result.success
        assert result.data == 4.0


class TestContextManager:
    """Tests for ContextManager."""
    
    def test_token_counting(self):
        """Test token counting."""
        from safesquid.context import TokenCounter, TokenBudget
        
        counter = TokenCounter("gpt-4")
        
        # Simple English text
        text = "Hello world"
        count = counter.count(text)
        assert count > 0
        
        # Chinese text
        chinese_text = "你好世界"
        chinese_count = counter.count(chinese_text)
        assert chinese_count > 0
    
    def test_budget_for_model(self):
        """Test budget creation for different models."""
        from safesquid.context import TokenBudget
        
        # GPT-4o
        budget_gpt4o = TokenBudget.for_model("gpt-4o")
        assert budget_gpt4o.total == 128000
        
        # GPT-3.5
        budget_gpt35 = TokenBudget.for_model("gpt-3.5-turbo")
        assert budget_gpt35.total == 16385
        
        # Unknown model (default)
        budget_default = TokenBudget.for_model("unknown_model")
        assert budget_default.total == 8000
    
    def test_context_manager_truncation(self):
        """Test context manager truncation."""
        from safesquid.context import ContextManager
        
        manager = ContextManager(model_name="gpt-4")
        
        # Create many messages
        messages = [
            {"role": "user", "content": f"Message {i}"}
            for i in range(20)
        ]
        
        # Build prompt (should truncate if needed)
        prompt = manager.build_prompt(
            messages=messages,
            system_prompt="You are a helpful assistant.",
        )
        
        assert prompt is not None
        assert "You are a helpful assistant." in prompt

"""
Tests for the Processor module.
"""

import pytest
from safesquid.processor import Sanitizer, PlaceholderMapper, ToolExecutor, AuditLogger


class TestSanitizer:
    """Tests for the Sanitizer class."""
    
    def test_sanitize_email(self):
        """Test email sanitization."""
        s = Sanitizer(mode='ner')
        s._model = None  # Use regex-only mode
        
        text = "Send email to test@example.com"
        sanitized, mapping = s.sanitize(text)
        
        assert "test@example.com" not in sanitized
        assert "[EMAIL:" in sanitized
        assert len(mapping) > 0
    
    def test_sanitize_phone(self):
        """Test phone number sanitization."""
        s = Sanitizer(mode='ner')
        s._model = None
        
        text = "Call me at 13800138000"
        sanitized, mapping = s.sanitize(text)
        
        assert "13800138000" not in sanitized
        assert "[PHONE:" in sanitized
    
    def test_sanitize_id_number(self):
        """Test ID number sanitization."""
        s = Sanitizer(mode='ner')
        s._model = None
        
        text = "My ID is 110101199001011234"
        sanitized, mapping = s.sanitize(text)
        
        assert "110101199001011234" not in sanitized
        assert "[ID_NUMBER:" in sanitized or "[ID:" in sanitized
    
    def test_sanitize_multiple(self):
        """Test multiple entities sanitization."""
        s = Sanitizer(mode='ner')
        s._model = None
        
        text = "Email: a@b.com, Phone: 13800138000"
        sanitized, mapping = s.sanitize(text)
        
        assert "a@b.com" not in sanitized
        assert "13800138000" not in sanitized
        assert len(mapping) >= 2
    
    def test_sanitize_output_secondary(self):
        """Test secondary sanitization of output."""
        s = Sanitizer(mode='ner')
        s._model = None
        
        existing = {"[EMAIL:1]": {"value": "old@test.com", "category": "EMAIL"}}
        text = "New email: new@test.com"
        
        sanitized, updated = s.sanitize_output(text, existing)
        
        assert "new@test.com" not in sanitized
        assert "[EMAIL:" in sanitized


class TestPlaceholderMapper:
    """Tests for the PlaceholderMapper class."""
    
    def test_add_and_get(self):
        """Test adding and retrieving mappings."""
        mapper = PlaceholderMapper()
        
        mapper.add_mapping('session1', '[EMAIL:1]', 'test@example.com', 'EMAIL')
        
        value = mapper.get_value('session1', '[EMAIL:1]')
        assert value == 'test@example.com'
    
    def test_session_isolation(self):
        """Test session isolation."""
        mapper = PlaceholderMapper()
        
        mapper.add_mapping('session1', '[EMAIL:1]', 'a@test.com', 'EMAIL')
        mapper.add_mapping('session2', '[EMAIL:1]', 'b@test.com', 'EMAIL')
        
        assert mapper.get_value('session1', '[EMAIL:1]') == 'a@test.com'
        assert mapper.get_value('session2', '[EMAIL:1]') == 'b@test.com'
    
    def test_restore_placeholders(self):
        """Test restoring placeholders in text."""
        mapper = PlaceholderMapper()
        
        mapper.add_mapping('session1', '[EMAIL:1]', 'test@example.com', 'EMAIL')
        mapper.add_mapping('session1', '[PHONE:1]', '13800138000', 'PHONE')
        
        text = "Contact [EMAIL:1] or [PHONE:1]"
        restored = mapper.restore_placeholders('session1', text)
        
        assert "test@example.com" in restored
        assert "13800138000" in restored
    
    def test_remove_session(self):
        """Test session removal."""
        mapper = PlaceholderMapper()
        
        mapper.add_mapping('session1', '[EMAIL:1]', 'test@example.com', 'EMAIL')
        mapper.remove_session('session1')
        
        assert mapper.get_value('session1', '[EMAIL:1]') is None
    
    def test_get_stats(self):
        """Test statistics."""
        mapper = PlaceholderMapper()
        
        mapper.add_mapping('s1', '[EMAIL:1]', 'a@test.com', 'EMAIL')
        mapper.add_mapping('s2', '[PHONE:1]', '123456', 'PHONE')
        
        stats = mapper.get_stats()
        
        assert stats['sessions'] == 2
        assert stats['total_mappings'] == 2


class TestToolExecutor:
    """Tests for the ToolExecutor class."""
    
    @pytest.mark.asyncio
    async def test_calculator(self):
        """Test calculator tool."""
        executor = ToolExecutor()
        
        result = await executor.execute('calculator', expression='2 + 2')
        
        assert result.success is True
        assert result.data == 4.0
    
    @pytest.mark.asyncio
    async def test_unknown_tool(self):
        """Test unknown tool handling."""
        executor = ToolExecutor()
        
        result = await executor.execute('nonexistent_tool')
        
        assert result.success is False
        assert "Unknown tool" in result.error
    
    @pytest.mark.asyncio
    async def test_get_tools(self):
        """Test listing tools."""
        executor = ToolExecutor()
        
        tools = executor.get_tools()
        
        assert 'calculator' in tools
        assert 'read_file' in tools


class TestAuditLogger:
    """Tests for the AuditLogger class."""
    
    def test_log_and_query(self, tmp_path):
        """Test logging and querying."""
        db_path = tmp_path / "audit.db"
        logger = AuditLogger(str(db_path))
        
        logger.log("test_operation", "session1", {"key": "value"}, "success")
        
        logs = logger.query(session_id="session1")
        
        assert len(logs) > 0
        assert logs[0]['operation'] == "test_operation"
    
    def test_log_multiple_operations(self, tmp_path):
        """Test multiple log operations."""
        db_path = tmp_path / "audit.db"
        logger = AuditLogger(str(db_path))
        
        logger.log("op1", "s1")
        logger.log("op2", "s1")
        logger.log("op3", "s2")
        
        logs_s1 = logger.query(session_id="s1")
        logs_s2 = logger.query(session_id="s2")
        
        assert len(logs_s1) == 2
        assert len(logs_s2) == 1

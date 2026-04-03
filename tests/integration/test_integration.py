"""
Integration Tests for SafeSquid

Tests the integration between multiple modules.
"""

import pytest
import os
from pathlib import Path

from safesquid.processor import Sanitizer, PlaceholderMapper, ToolExecutor, AuditLogger
from safesquid.memory.sqlite import SQLiteMemory
from safesquid.config import ConfigManager
from safesquid.mcp.client import MCPClient
from safesquid.providers import OpenAIProvider


class TestProcessorIntegration:
    """Tests for processor module integration."""
    
    def test_full_sanitization_flow(self, tmp_path):
        """Test complete sanitization workflow."""
        # Setup
        sanitizer = Sanitizer(mode='ner')
        sanitizer._model = None  # Use regex mode
        mapper = PlaceholderMapper()
        
        # Process input
        text = "Send email to test@example.com and call 13800138000"
        sanitized, mapping = sanitizer.sanitize(text)
        
        # Store mappings
        session_id = "test_session"
        for placeholder, info in mapping.items():
            mapper.add_mapping(
                session_id, placeholder, 
                info["value"], info["category"]
            )
        
        # Verify sanitization
        assert "test@example.com" not in sanitized
        assert "13800138000" not in sanitized
        
        # Verify restoration
        restored = mapper.restore_placeholders(session_id, sanitized)
        assert "test@example.com" in restored
        assert "13800138000" in restored
    
    def test_secondary_sanitization(self):
        """Test secondary sanitization of external output."""
        sanitizer = Sanitizer(mode='ner')
        sanitizer._model = None
        
        # Initial mapping
        existing = {"[EMAIL:1]": {"value": "original@test.com", "category": "EMAIL"}}
        
        # External output contains new sensitive data
        external_output = "Sent to new@example.com successfully"
        
        sanitized, updated = sanitizer.sanitize_output(external_output, existing)
        
        assert "new@example.com" not in sanitized
        assert "[EMAIL:" in sanitized


class TestMemoryIntegration:
    """Tests for memory module integration."""
    
    def test_memory_with_sanitization(self, tmp_path):
        """Test memory storage with sanitized data."""
        db_path = tmp_path / "test.db"
        sanitizer = Sanitizer(mode='ner')
        sanitizer._model = None
        memory = SQLiteMemory(str(db_path))
        
        # Sanitize and store
        original = "Contact: user@example.com"
        sanitized, _ = sanitizer.sanitize(original)
        
        memory.add_message('session1', 'user', sanitized)
        memory.add_message('session1', 'assistant', 'Message stored')
        
        # Retrieve
        messages = memory.get_messages('session1', limit=10)
        
        assert len(messages) == 2
        assert "user@example.com" not in messages[0]['content']
    
    def test_session_lifecycle(self, tmp_path):
        """Test complete session lifecycle."""
        db_path = tmp_path / "test.db"
        memory = SQLiteMemory(str(db_path))
        
        # Create session
        memory.add_message('session1', 'user', 'Hello')
        memory.add_message('session1', 'assistant', 'Hi!')
        memory.update_profile('session1', {'name': 'Test'})
        
        # Verify
        assert len(memory.get_messages('session1')) == 2
        assert memory.get_profile('session1')['name'] == 'Test'
        
        # Clear session
        memory.clear_session('session1')
        
        # Verify cleared
        assert len(memory.get_messages('session1')) == 0
        assert memory.get_profile('session1') is None


class TestConfigIntegration:
    """Tests for config module integration."""
    
    def test_config_with_env(self, tmp_path, monkeypatch):
        """Test configuration with environment variables."""
        monkeypatch.setenv('TEST_API_KEY', 'test-key-123')
        monkeypatch.setenv('TEST_DB_PATH', str(tmp_path / 'test.db'))
        
        config_file = tmp_path / "config.yaml"
        config_file.write_text(f"""
local_processor:
  model: "ner"
  
reasoning:
  base_url: "https://api.test.com"
  api_key: ${{TEST_API_KEY}}
  model_name: "test-model"

memory:
  short_term:
    path: ${{TEST_DB_PATH}}
""")
        
        cfg = ConfigManager(str(config_file))
        
        assert cfg.get('reasoning.api_key') == 'test-key-123'
        assert cfg.get('memory.short_term.path') == str(tmp_path / 'test.db')


class TestMCPClient:
    """Tests for MCP client module."""
    
    def test_add_server(self):
        """Test adding MCP server configuration."""
        client = MCPClient()
        
        client.add_server('test_server', {
            'transport': 'sse',
            'url': 'https://test.example.com/mcp',
            'headers': {'Authorization': 'Bearer test-token'}
        })
        
        assert 'test_server' in client._servers
        assert client._servers['test_server'].url == 'https://test.example.com/mcp'
    
    def test_remove_server(self):
        """Test removing MCP server."""
        client = MCPClient()
        
        client.add_server('temp_server', {
            'transport': 'sse',
            'url': 'https://temp.example.com'
        })
        
        client.remove_server('temp_server')
        assert 'temp_server' not in client._servers
    
    @pytest.mark.asyncio
    async def test_list_tools_unavailable(self):
        """Test listing tools when server not configured."""
        client = MCPClient()
        
        # Should return empty list for unconfigured server
        tools = await client.list_tools('nonexistent')
        assert tools == []
    
    @pytest.mark.asyncio
    async def test_call_tool_unavailable(self):
        """Test calling tool when server not available."""
        client = MCPClient()
        
        with pytest.raises(ValueError, match="Unknown server"):
            await client.call_tool('nonexistent', 'test_tool', {})


class TestOpenAIProvider:
    """Tests for OpenAI provider module."""
    
    def test_provider_initialization(self):
        """Test provider initialization."""
        provider = OpenAIProvider(
            model_name="gpt-4o",
            base_url="https://api.openai.com/v1",
            api_key="test-key"
        )
        
        assert provider.model_name == "gpt-4o"
        assert provider.base_url == "https://api.openai.com/v1"
    
    def test_provider_from_config(self):
        """Test creating provider from config."""
        config = {
            'model_name': 'gpt-3.5-turbo',
            'base_url': 'https://api.example.com/v1',
            'api_key': 'test-key',
            'params': {'temperature': 0.5}
        }
        
        provider = OpenAIProvider.from_config(config)
        
        assert provider.model_name == 'gpt-3.5-turbo'
        assert provider.config.get('temperature') == 0.5
    
    @pytest.mark.asyncio
    async def test_chat_without_api_key(self):
        """Test chat completion without valid API key."""
        provider = OpenAIProvider(
            model_name="gpt-4o",
            base_url="https://api.openai.com/v1",
            api_key="invalid-key"
        )
        
        # Should raise error with invalid key
        with pytest.raises(Exception):
            await provider.chat([{"role": "user", "content": "Hello"}])


class TestEndToEnd:
    """End-to-end integration tests."""
    
    def test_full_workflow(self, tmp_path):
        """Test complete workflow from config to execution."""
        # Setup configuration
        config_file = tmp_path / "config.yaml"
        config_file.write_text(f"""
local_processor:
  model: "ner"
  sandbox: true

reasoning:
  base_url: "https://api.openai.com/v1"
  api_key: "test-key"
  model_name: "gpt-4o"

memory:
  short_term:
    path: "{tmp_path}/memory.db"
  long_term:
    path: "{tmp_path}/long_term.db"

audit:
  path: "{tmp_path}/audit.db"
""")
        
        # Load config
        cfg = ConfigManager(str(config_file))
        assert cfg.validate()
        
        # Initialize components
        sanitizer = Sanitizer(mode=cfg.get('local_processor.model'))
        sanitizer._model = None  # Use regex mode for testing
        mapper = PlaceholderMapper()
        memory = SQLiteMemory(cfg.get('memory.short_term.path'))
        audit = AuditLogger(cfg.get('audit.path'))
        
        # Process user input
        user_input = "Email me at test@example.com"
        sanitized, mapping = sanitizer.sanitize(user_input)
        
        # Store mappings
        session_id = "e2e_session"
        for ph, info in mapping.items():
            mapper.add_mapping(session_id, ph, info['value'], info['category'])
        
        # Store in memory
        memory.add_message(session_id, 'user', sanitized)
        
        # Log operation
        audit.log("sanitize", session_id, {"input": sanitized})
        
        # Verify
        assert "test@example.com" not in sanitized
        assert memory.get_messages(session_id)[0]['content'] == sanitized
        
        # Cleanup
        memory.clear_session(session_id)
        mapper.remove_session(session_id)

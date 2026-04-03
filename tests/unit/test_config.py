"""
Tests for the Config module.
"""

import pytest
import os
from safesquid.config import ConfigManager


class TestConfigManager:
    """Tests for the ConfigManager class."""
    
    def test_load_config(self, tmp_path):
        """Test loading configuration from file."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
local_processor:
  model: "ner"
  sandbox: true

reasoning:
  model_name: "gpt-4o"
  base_url: "https://api.openai.com/v1"
""")
        
        cfg = ConfigManager(str(config_file))
        
        assert cfg.get('local_processor.model') == 'ner'
        assert cfg.get('reasoning.model_name') == 'gpt-4o'
    
    def test_env_substitution(self, tmp_path, monkeypatch):
        """Test environment variable substitution."""
        monkeypatch.setenv('TEST_API_KEY', 'secret-key-123')
        
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
reasoning:
  api_key: ${TEST_API_KEY}
""")
        
        cfg = ConfigManager(str(config_file))
        
        assert cfg.get('reasoning.api_key') == 'secret-key-123'
    
    def test_default_config(self):
        """Test default configuration values."""
        cfg = ConfigManager()
        
        assert cfg.get('local_processor.model') == 'ner'
        assert cfg.get('reasoning.base_url') == 'https://api.openai.com/v1'
    
    def test_validate_config(self, tmp_path):
        """Test configuration validation."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
reasoning:
  base_url: "https://api.openai.com/v1"
""")
        
        cfg = ConfigManager(str(config_file))
        
        assert cfg.validate() is True
    
    def test_validate_invalid_model(self, tmp_path):
        """Test validation with invalid model."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
local_processor:
  model: "invalid_model"
  
reasoning:
  base_url: "https://api.openai.com/v1"
""")
        
        cfg = ConfigManager(str(config_file))
        
        with pytest.raises(ValueError, match="Invalid local_processor.model"):
            cfg.validate()
    
    def test_deep_merge(self, tmp_path):
        """Test deep merge of configurations."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
local_processor:
  model: "qwen1.5b"
  
reasoning:
  model_name: "custom-model"
""")
        
        cfg = ConfigManager(str(config_file))
        
        # Should have merged values
        assert cfg.get('local_processor.model') == 'qwen1.5b'
        # Should have default value
        assert cfg.get('local_processor.sandbox') is True
        # Should have custom value
        assert cfg.get('reasoning.model_name') == 'custom-model'
    
    def test_get_section(self, tmp_path):
        """Test getting a configuration section."""
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
local_processor:
  model: "ner"
  sandbox: true
""")
        
        cfg = ConfigManager(str(config_file))
        section = cfg.get_section('local_processor')
        
        assert section['model'] == 'ner'
        assert section['sandbox'] is True
    
    def test_save_config(self, tmp_path):
        """Test saving configuration."""
        config_file = tmp_path / "config.yaml"
        
        cfg = ConfigManager()
        cfg.save(str(config_file))
        
        assert config_file.exists()
        
        # Load and verify
        cfg2 = ConfigManager(str(config_file))
        assert cfg2.get('local_processor.model') == 'ner'

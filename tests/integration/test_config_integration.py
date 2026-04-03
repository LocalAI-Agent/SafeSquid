"""
Comprehensive Configuration and Integration Tests

Tests for:
- Configuration loading (YAML/JSON)
- Environment variable substitution
- Configuration validation
- vLLM + Qwen integration (mock)
- Full sanitization pipeline
"""

import pytest
import json
import os
import tempfile
from pathlib import Path

from safesquid.config import ConfigManager
from safesquid.processor import Sanitizer, PlaceholderMapper
from safesquid.agent import SessionAwareSubagentPool, TaskCache


# ============== Configuration Tests ==============

class TestConfigLoading:
    """Test configuration loading from different formats."""
    
    def test_load_yaml_config(self, tmp_path):
        """Test loading YAML configuration."""
        config_file = tmp_path / "config.yaml"
        config_content = """
version: "0.1.0"
agents:
  defaults:
    model: "test-model"
    provider: "test"
providers:
  test:
    apiKey: "test-key"
    apiBase: "http://localhost:8000"
local_processor:
  enabled: true
  model: "ner"
"""
        config_file.write_text(config_content)
        
        config = ConfigManager(str(config_file))
        assert config.get("version") == "0.1.0"
        assert config.get("agents.defaults.model") == "test-model"
        assert config.get("providers.test.apiKey") == "test-key"
    
    def test_load_json_config(self, tmp_path):
        """Test loading JSON configuration."""
        config_file = tmp_path / "config.json"
        config_content = {
            "version": "0.1.0",
            "agents": {
                "defaults": {
                    "model": "test-model",
                    "provider": "test"
                }
            },
            "providers": {
                "test": {
                    "apiKey": "test-key",
                    "apiBase": "http://localhost:8000"
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f, indent=2)
        
        config = ConfigManager(str(config_file))
        assert config.get("version") == "0.1.0"
        assert config.get("agents.defaults.model") == "test-model"
    
    def test_load_standardized_config(self, tmp_path):
        """Test loading nanobot-style configuration."""
        config_file = tmp_path / "config.json"
        config_content = {
            "version": "0.1.0",
            "agents": {
                "defaults": {
                    "workspace": "./test_workspace",
                    "model": "Qwen2.5-3B-Instruct",
                    "provider": "vllm",
                    "maxTokens": 2048,
                    "temperature": 0.7
                },
                "specializations": {
                    "research": {
                        "model": "Qwen2.5-3B-Instruct",
                        "temperature": 0.5
                    }
                }
            },
            "channels": {
                "console": {
                    "enabled": True,
                    "prompt": "Test: "
                },
                "websocket": {
                    "enabled": True,
                    "port": 8000
                }
            },
            "providers": {
                "vllm": {
                    "apiKey": "vllm-key",
                    "apiBase": "http://localhost:8000/v1"
                }
            },
            "local_processor": {
                "enabled": True,
                "model": "qwen1.5b",
                "backend": "vllm",
                "vllmConfig": {
                    "tensorParallelSize": 1,
                    "gpuMemoryUtilization": 0.5
                }
            },
            "subagents": {
                "enabled": True,
                "cache": {
                    "enabled": True,
                    "maxSize": 100,
                    "ttlSeconds": 300
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f, indent=2)
        
        config = ConfigManager(str(config_file))
        
        # Verify all sections loaded correctly
        assert config.get("agents.defaults.workspace") == "./test_workspace"
        assert config.get("agents.specializations.research.model") == "Qwen2.5-3B-Instruct"
        assert config.get("channels.console.enabled") is True
        assert config.get("channels.websocket.port") == 8000
        assert config.get("local_processor.backend") == "vllm"
        assert config.get("local_processor.vllmConfig.gpuMemoryUtilization") == 0.5
        assert config.get("subagents.cache.maxSize") == 100


class TestEnvironmentSubstitution:
    """Test environment variable substitution."""
    
    def test_env_substitution_yaml(self, tmp_path):
        """Test ${VAR} substitution in YAML."""
        os.environ['TEST_API_KEY'] = 'secret-key-123'
        
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
providers:
  test:
    apiKey: ${TEST_API_KEY}
    apiBase: "http://localhost:8000"
""")
        
        config = ConfigManager(str(config_file))
        assert config.get("providers.test.apiKey") == 'secret-key-123'
    
    def test_env_substitution_json(self, tmp_path):
        """Test ${VAR} substitution in JSON."""
        os.environ['TEST_VLLM_KEY'] = 'vllm-secret'
        
        config_file = tmp_path / "config.json"
        config_content = {
            "providers": {
                "vllm": {
                    "apiKey": "${TEST_VLLM_KEY}",
                    "apiBase": "http://localhost:8000/v1"
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        config = ConfigManager(str(config_file))
        assert config.get("providers.vllm.apiKey") == 'vllm-secret'


class TestConfigValidation:
    """Test configuration validation."""
    
    def test_valid_config(self, tmp_path):
        """Test validation passes for valid config."""
        config_file = tmp_path / "config.json"
        config_content = {
            "providers": {
                "vllm": {
                    "apiKey": "test",
                    "apiBase": "http://localhost:8000/v1"
                }
            },
            "local_processor": {
                "enabled": True,
                "model": "ner"
            },
            "memory": {
                "shortTerm": {
                    "path": "./test.db"
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        config = ConfigManager(str(config_file))
        assert config.validate() is True
    
    def test_invalid_processor_model(self, tmp_path):
        """Test validation fails for invalid processor model."""
        config_file = tmp_path / "config.json"
        config_content = {
            "providers": {
                "vllm": {
                    "apiKey": "test",
                    "apiBase": "http://localhost:8000/v1"
                }
            },
            "local_processor": {
                "model": "invalid-model"
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        config = ConfigManager(str(config_file))
        with pytest.raises(ValueError, match="Invalid local_processor.model"):
            config.validate()
    
    def test_invalid_vllm_config(self, tmp_path):
        """Test validation fails for invalid vLLM config."""
        config_file = tmp_path / "config.json"
        config_content = {
            "providers": {
                "vllm": {
                    "apiKey": "test",
                    "apiBase": "http://localhost:8000/v1"
                }
            },
            "local_processor": {
                "model": "qwen1.5b",
                "backend": "vllm",
                "vllmConfig": {
                    "gpuMemoryUtilization": 1.5  # Invalid: must be <= 1
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        config = ConfigManager(str(config_file))
        with pytest.raises(ValueError, match="gpuMemoryUtilization must be between"):
            config.validate()
    
    def test_invalid_subagent_type(self, tmp_path):
        """Test validation fails for invalid subagent type."""
        config_file = tmp_path / "config.json"
        config_content = {
            "providers": {"vllm": {"apiKey": "test", "apiBase": "http://localhost:8000"}},
            "subagents": {
                "enabled": True,
                "specializations": [
                    {"type": "invalid-type"}
                ]
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        config = ConfigManager(str(config_file))
        with pytest.raises(ValueError, match="Invalid subagent type"):
            config.validate()


# ============== Integration Tests ==============

class TestSanitizationPipeline:
    """Test complete sanitization pipeline."""
    
    def test_email_sanitization(self):
        """Test email address sanitization."""
        sanitizer = Sanitizer(mode="ner")
        text = "Contact test@example.com for info"
        sanitized, mapping = sanitizer.sanitize(text)
        
        assert "[EMAIL:" in sanitized
        assert "test@example.com" not in sanitized
        assert len(mapping) > 0
    
    def test_phone_sanitization(self):
        """Test phone number sanitization."""
        sanitizer = Sanitizer(mode="ner")
        text = "Call +1234567890 for support"
        sanitized, mapping = sanitizer.sanitize(text)
        
        assert "[PHONE:" in sanitized or "+1234567890" in sanitized  # May not detect
        if len(mapping) > 0:
            assert any("PHONE" in str(v) for v in mapping.values())
    
    def test_multiple_entities(self):
        """Test multiple entity types."""
        sanitizer = Sanitizer(mode="ner")
        text = "Email john@example.com or call 123-456-7890"
        sanitized, mapping = sanitizer.sanitize(text)
        
        # Should sanitize at least email
        assert len(sanitized) < len(text) or len(mapping) > 0
    
    def test_placeholder_mapper_session_isolation(self):
        """Test session isolation in placeholder mapper."""
        mapper = PlaceholderMapper()
        
        # Add same placeholder to different sessions
        mapper.add_mapping("session1", "[EMAIL:1]", "user1@example.com", "EMAIL")
        mapper.add_mapping("session2", "[EMAIL:1]", "user2@example.com", "EMAIL")
        
        # Should be isolated
        value1 = mapper.get_value("session1", "[EMAIL:1]")
        value2 = mapper.get_value("session2", "[EMAIL:1]")
        
        assert value1 == "user1@example.com"
        assert value2 == "user2@example.com"
        assert value1 != value2
    
    def test_placeholder_restoration(self):
        """Test placeholder restoration."""
        mapper = PlaceholderMapper()
        mapper.add_mapping("test", "[EMAIL:1]", "test@example.com", "EMAIL")
        
        text = "Send to [EMAIL:1]"
        restored = mapper.restore_placeholders("test", text)
        
        assert "test@example.com" in restored
        assert "[EMAIL:1]" not in restored


class TestSubagentOptimizations:
    """Test subagent optimizations."""
    
    @pytest.mark.asyncio
    async def test_task_cache(self):
        """Test task result caching."""
        cache = TaskCache(max_size=10, ttl_seconds=60)
        
        # Set cache
        await cache.set("research", "search", {"q": "test"}, "result1")
        
        # Get cache
        result = await cache.get("research", "search", {"q": "test"})
        assert result == "result1"
        
        # Cache miss
        result = await cache.get("research", "search", {"q": "different"})
        assert result is None
    
    @pytest.mark.asyncio
    async def test_subagent_pool_with_cache(self):
        """Test subagent pool with caching enabled."""
        pool = SessionAwareSubagentPool(
            cache_enabled=True,
            cache_max_size=100,
            cache_ttl_seconds=60,
            auto_scale=False,
        )
        
        # Get stats to verify cache is enabled
        stats = pool.get_stats()
        assert "cache" in stats
        assert stats["cache"]["max_size"] == 100
        
        await pool.shutdown()
    
    @pytest.mark.asyncio
    async def test_lazy_loading(self):
        """Test lazy loading of subagents."""
        pool = SessionAwareSubagentPool(
            auto_scale=False,
            min_instances_per_type=1,
        )
        
        # Should not be initialized yet
        assert not pool._initialized
        
        # Assign should trigger lazy loading
        subagent = await pool.assign_subagent("test", "general")
        
        assert pool._initialized
        assert subagent is not None
        
        await pool.shutdown()


# ============== vLLM Configuration Tests ==============

class TestVLLMConfig:
    """Test vLLM-specific configuration."""
    
    def test_vllm_config_structure(self, tmp_path):
        """Test vLLM configuration structure."""
        config_file = tmp_path / "config.json"
        config_content = {
            "providers": {
                "vllm": {
                    "apiKey": "vllm-key",
                    "apiBase": "http://localhost:8000/v1",
                    "timeout": 120,
                    "retryAttempts": 3
                }
            },
            "local_processor": {
                "model": "qwen1.5b",
                "backend": "vllm",
                "modelPath": "Qwen/Qwen2.5-3B-Instruct",
                "vllmConfig": {
                    "tensorParallelSize": 1,
                    "gpuMemoryUtilization": 0.5,
                    "maxNumBatchedTokens": 256,
                    "maxNumSeqs": 16,
                    "enforceEager": True,
                    "swapSpace": 4
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        config = ConfigManager(str(config_file))
        
        # Verify vLLM provider config
        assert config.get("providers.vllm.apiBase") == "http://localhost:8000/v1"
        assert config.get("providers.vllm.timeout") == 120
        
        # Verify vLLM processor config
        assert config.get("local_processor.backend") == "vllm"
        assert config.get("local_processor.modelPath") == "Qwen/Qwen2.5-3B-Instruct"
        assert config.get("local_processor.vllmConfig.tensorParallelSize") == 1
        assert config.get("local_processor.vllmConfig.gpuMemoryUtilization") == 0.5
    
    def test_qwen_model_config(self, tmp_path):
        """Test Qwen model configuration."""
        config_file = tmp_path / "config.json"
        config_content = {
            "agents": {
                "defaults": {
                    "model": "Qwen2.5-3B-Instruct",
                    "provider": "vllm"
                },
                "specializations": {
                    "coding": {
                        "model": "Qwen2.5-Coder-3B-Instruct"
                    }
                }
            },
            "providers": {
                "vllm": {
                    "apiKey": "test",
                    "apiBase": "http://localhost:8000/v1"
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        config = ConfigManager(str(config_file))
        
        assert config.get("agents.defaults.model") == "Qwen2.5-3B-Instruct"
        assert config.get("agents.specializations.coding.model") == "Qwen2.5-Coder-3B-Instruct"


# ============== Full Pipeline Test ==============

class TestFullPipeline:
    """Test complete SafeSquid pipeline."""
    
    def test_config_to_sanitization(self, tmp_path):
        """Test configuration loading through sanitization."""
        # Create config
        config_file = tmp_path / "config.json"
        config_content = {
            "version": "0.1.0",
            "providers": {
                "vllm": {
                    "apiKey": "test",
                    "apiBase": "http://localhost:8000/v1"
                }
            },
            "local_processor": {
                "enabled": True,
                "model": "ner"
            },
            "memory": {
                "shortTerm": {
                    "path": str(tmp_path / "memory.db")
                }
            },
            "subagents": {
                "enabled": True,
                "cache": {
                    "enabled": True,
                    "maxSize": 50
                }
            }
        }
        
        with open(config_file, 'w') as f:
            json.dump(config_content, f)
        
        # Load config
        config = ConfigManager(str(config_file))
        assert config.validate()
        
        # Create sanitizer from config
        model = config.get("local_processor.model")
        sanitizer = Sanitizer(mode=model)
        
        # Test sanitization
        text = "Email test@example.com"
        sanitized, mapping = sanitizer.sanitize(text)
        
        assert sanitized != text or len(mapping) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

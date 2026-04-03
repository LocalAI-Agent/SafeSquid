"""
Configuration Manager

Loads and validates configuration from YAML/JSON files.
Supports nanobot-style configuration format.
"""

import os
import re
import json
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


class ConfigManager:
    """
    Manages application configuration.

    Features:
    - YAML and JSON configuration files
    - Environment variable substitution
    - Configuration validation
    - Default values
    - Nanobot-style format support
    """

    DEFAULT_CONFIG = {
        "version": "0.1.0",
        "agents": {
            "defaults": {
                "workspace": "./data/workspace",
                "model": "gpt-4o",
                "provider": "openai",
                "maxTokens": 2048,
                "temperature": 0.7,
                "maxToolIterations": 10,
            }
        },
        "local_processor": {
            "enabled": True,
            "model": "ner",
            "sandbox": True,
        },
        "reasoning": {
            "model": "openai",
            "base_url": "https://api.openai.com/v1",
            "model_name": "gpt-4o",
        },
        "providers": {
            "openai": {
                "apiKey": "${OPENAI_API_KEY}",
                "apiBase": "https://api.openai.com/v1",
            }
        },
        "memory": {
            "shortTerm": {
                "backend": "sqlite",
                "path": "./data/memory/short_term.db",
            },
            "longTerm": {
                "backend": "sqlite_vec",
                "path": "./data/memory/long_term.db",
            },
        },
        "audit": {
            "enabled": True,
            "path": "./data/audit/audit.db",
            "retentionDays": 30,
        },
        "streaming": {
            "enabled": True,
            "displayMode": "gemini_cli",
        },
        "subagents": {
            "enabled": True,
            "sessionAware": {
                "enabled": True,
                "defaultPoolSize": 2,
            },
            "cache": {
                "enabled": True,
                "maxSize": 1000,
                "ttlSeconds": 3600,
            },
        },
    }

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize configuration manager.

        Args:
            config_path: Path to configuration file
        """
        self.config_path = config_path
        self._config: Dict[str, Any] = {}

        if config_path:
            self.load(config_path)
        else:
            self._config = self.DEFAULT_CONFIG.copy()
    
    def load(self, path: str) -> Dict[str, Any]:
        """
        Load configuration from a YAML or JSON file.

        Args:
            path: Path to configuration file

        Returns:
            Configuration dictionary
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")

        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()

        # Substitute environment variables
        content = self._substitute_env(content)

        # Parse based on file extension
        if path.suffix.lower() in ['.json']:
            raw_config = json.loads(content)
        else:
            # YAML (default)
            raw_config = yaml.safe_load(content)

        # Merge with defaults
        self._config = self._deep_merge(
            self.DEFAULT_CONFIG,
            raw_config or {}
        )

        return self._config
    
    def _substitute_env(self, content: str) -> str:
        """
        Substitute environment variables in content.
        
        Supports ${VAR_NAME} syntax.
        """
        pattern = r'\$\{([^}]+)\}'
        
        def replace(match):
            var_name = match.group(1)
            return os.environ.get(var_name, match.group(0))
        
        return re.sub(pattern, replace, content)
    
    def _deep_merge(self, base: Dict[str, Any], 
                    override: Dict[str, Any]) -> Dict[str, Any]:
        """Deep merge two dictionaries."""
        result = base.copy()
        
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = self._deep_merge(result[key], value)
            else:
                result[key] = value
        
        return result
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get a configuration value by dot-notation key.
        
        Args:
            key: Configuration key (e.g., "reasoning.model_name")
            default: Default value if not found
            
        Returns:
            Configuration value
        """
        keys = key.split(".")
        value = self._config
        
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        
        return value
    
    def get_section(self, section: str) -> Dict[str, Any]:
        """
        Get a configuration section.
        
        Args:
            section: Section name
            
        Returns:
            Section dictionary
        """
        return self._config.get(section, {})
    
    def validate(self) -> bool:
        """
        Validate the configuration.

        Returns:
            True if valid

        Raises:
            ValueError: If configuration is invalid
        """
        # Validate providers
        providers = self.get_section("providers")
        if not providers:
            raise ValueError("At least one provider must be configured")
        
        for provider_name, provider_config in providers.items():
            if not provider_config.get("apiKey") and not provider_config.get("api_key"):
                # Allow local providers without API key
                if "localhost" not in provider_config.get("apiBase", ""):
                    raise ValueError(f"Provider '{provider_name}' requires apiKey")

        # Validate local_processor
        processor = self.get_section("local_processor")
        if processor.get("enabled", True):
            model = processor.get("model", "ner")
            valid_models = ["ner", "qwen1.5b", "qwen7b"]
            if model not in valid_models:
                raise ValueError(
                    f"Invalid local_processor.model: {model}. "
                    f"Must be one of: {', '.join(valid_models)}"
                )
            
            # Validate vLLM config if using vLLM backend
            if processor.get("backend") == "vllm":
                vllm_config = processor.get("vllmConfig", {})
                if vllm_config:
                    if "gpuMemoryUtilization" in vllm_config:
                        util = vllm_config["gpuMemoryUtilization"]
                        if not (0 < util <= 1):
                            raise ValueError("vllmConfig.gpuMemoryUtilization must be between 0 and 1")

        # Validate memory configuration
        memory = self.get_section("memory")
        if memory:
            short_term = memory.get("shortTerm", {})
            if not short_term.get("path"):
                raise ValueError("memory.shortTerm.path is required")

        # Validate subagents configuration
        subagents = self.get_section("subagents")
        if subagents and subagents.get("enabled"):
            specializations = subagents.get("specializations", [])
            for spec in specializations:
                if "type" not in spec:
                    raise ValueError("Subagent specialization must have a 'type'")
                valid_types = ["general", "research", "writing", "coding", "analysis", "math"]
                if spec["type"] not in valid_types:
                    raise ValueError(f"Invalid subagent type: {spec['type']}")

        # Validate streaming configuration
        streaming = self.get_section("streaming")
        if streaming:
            display_mode = streaming.get("displayMode", "gemini_cli")
            valid_modes = ["gemini_cli", "verbose", "silent"]
            if display_mode not in valid_modes:
                raise ValueError(f"Invalid streaming.displayMode: {display_mode}")

        return True
    
    def save(self, path: str) -> None:
        """
        Save configuration to a file.

        Args:
            path: Output file path
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, 'w', encoding='utf-8') as f:
            if path.suffix.lower() in ['.json']:
                json.dump(self._config, f, indent=2, default=str)
            else:
                yaml.dump(self._config, f, default_flow_style=False)
    
    def __getitem__(self, key: str) -> Any:
        """Get configuration value."""
        return self.get(key)
    
    def __contains__(self, key: str) -> bool:
        """Check if key exists in configuration."""
        try:
            self.get(key)
            return True
        except (KeyError, TypeError):
            return False

"""
Configuration Manager

Loads and validates configuration from YAML files.
"""

import os
import re
from pathlib import Path
from typing import Any, Dict, Optional

import yaml


class ConfigManager:
    """
    Manages application configuration.
    
    Features:
    - YAML configuration files
    - Environment variable substitution
    - Configuration validation
    - Default values
    """
    
    DEFAULT_CONFIG = {
        "local_processor": {
            "model": "ner",
            "sandbox": True,
        },
        "reasoning": {
            "model": "openai",
            "base_url": "https://api.openai.com/v1",
            "model_name": "gpt-4o",
        },
        "memory": {
            "short_term": {
                "backend": "sqlite",
                "path": "./data/short_term.db",
            },
            "long_term": {
                "backend": "sqlite_vec",
                "path": "./data/long_term.db",
            },
        },
        "audit": {
            "enabled": True,
            "path": "./data/audit.db",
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
        Load configuration from a YAML file.
        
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
        
        # Parse YAML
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
        # Check required fields
        reasoning = self.get_section("reasoning")
        if not reasoning.get("base_url"):
            raise ValueError("reasoning.base_url is required")
        
        # Validate local_processor
        processor = self.get_section("local_processor")
        model = processor.get("model", "ner")
        if model not in ["ner", "qwen1.5b", "qwen7b"]:
            raise ValueError(
                f"Invalid local_processor.model: {model}. "
                "Must be one of: ner, qwen1.5b, qwen7b"
            )
        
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

"""
SafeSquid - Privacy-enhanced personal AI assistant framework

OpenClaw compatible with local sanitization for privacy protection.
"""

__version__ = "0.1.0"
__author__ = "SafeSquid Team"

from .processor import Sanitizer, PlaceholderMapper, ToolExecutor, AuditLogger
from .agent import AgentLoop, MemoryManager
from .config import ConfigManager
from .providers import OpenAIProvider

__all__ = [
    "Sanitizer",
    "PlaceholderMapper",
    "ToolExecutor",
    "AuditLogger",
    "AgentLoop",
    "MemoryManager",
    "ConfigManager",
    "OpenAIProvider",
]

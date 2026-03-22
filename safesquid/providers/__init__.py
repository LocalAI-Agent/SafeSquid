"""
SafeSquid Providers - LLM Provider Integration

Supports OpenAI-compatible APIs including OpenAI, vLLM, Ollama, etc.
"""

from .base import LLMProvider
from .openai import OpenAIProvider

__all__ = [
    "LLMProvider",
    "OpenAIProvider",
]

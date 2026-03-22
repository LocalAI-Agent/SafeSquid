"""
Base LLM Provider

Abstract base class for LLM providers.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class LLMProvider(ABC):
    """
    Abstract base class for LLM providers.
    
    All LLM providers must implement this interface.
    """
    
    def __init__(self, model_name: str, **kwargs):
        """
        Initialize the provider.
        
        Args:
            model_name: Model name to use
            **kwargs: Additional provider-specific arguments
        """
        self.model_name = model_name
        self.config = kwargs
    
    @abstractmethod
    async def complete(self, prompt: str, **kwargs) -> str:
        """
        Generate a completion for the given prompt.
        
        Args:
            prompt: Input prompt
            **kwargs: Additional generation parameters
            
        Returns:
            Generated text
        """
        pass
    
    @abstractmethod
    async def chat(self, messages: list, **kwargs) -> str:
        """
        Generate a chat completion.
        
        Args:
            messages: List of message dicts
            **kwargs: Additional generation parameters
            
        Returns:
            Generated response
        """
        pass
    
    def get_config(self) -> Dict[str, Any]:
        """Get provider configuration."""
        return {
            "model_name": self.model_name,
            **self.config
        }

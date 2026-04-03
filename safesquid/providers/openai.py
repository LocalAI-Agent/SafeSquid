"""
OpenAI-compatible LLM Provider

Supports OpenAI, vLLM, Ollama, and any OpenAI-compatible API.
"""

import json
import logging
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx

from .base import LLMProvider


logger = logging.getLogger(__name__)


class OpenAIProvider(LLMProvider):
    """
    OpenAI-compatible API provider.
    
    Supports:
    - OpenAI API
    - vLLM
    - Ollama (with OpenAI compatibility)
    - LocalAI
    - Any OpenAI-compatible endpoint
    """
    
    def __init__(self, 
                 model_name: str = "gpt-4o",
                 base_url: str = "https://api.openai.com/v1",
                 api_key: Optional[str] = None,
                 **kwargs):
        """
        Initialize OpenAI provider.
        
        Args:
            model_name: Model name
            base_url: API base URL
            api_key: API key (optional for local models)
            **kwargs: Additional parameters
        """
        super().__init__(model_name, **kwargs)
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None
    
    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None:
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                headers=headers,
                timeout=60.0
            )
        return self._client
    
    async def complete(self, prompt: str, **kwargs) -> str:
        """
        Generate a completion.
        
        Args:
            prompt: Input prompt
            **kwargs: Additional parameters (temperature, max_tokens, etc.)
            
        Returns:
            Generated text
        """
        client = await self._get_client()
        
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            **kwargs
        }
        
        try:
            response = await client.post("/completions", json=payload)
            response.raise_for_status()
            result = response.json()
            return result["choices"][0]["text"]
        except httpx.HTTPError as e:
            logger.error(f"Completion API error: {e}")
            raise RuntimeError(f"LLM completion failed: {e}")
    
    async def chat(self, messages: List[Dict[str, str]], **kwargs) -> str:
        """
        Generate a chat completion.

        Args:
            messages: List of message dicts with 'role' and 'content'
            **kwargs: Additional parameters

        Returns:
            Generated response
        """
        client = await self._get_client()

        payload = {
            "model": self.model_name,
            "messages": messages,
            **kwargs
        }

        try:
            response = await client.post("/chat/completions", json=payload)
            response.raise_for_status()
            result = response.json()
            return result["choices"][0]["message"]["content"]
        except httpx.HTTPError as e:
            logger.error(f"Chat API error: {e}")
            raise RuntimeError(f"LLM chat completion failed: {e}")

    async def chat_stream(
        self, 
        messages: List[Dict[str, str]], 
        **kwargs
    ) -> AsyncIterator[str]:
        """
        Generate a streaming chat completion.
        
        Gemini CLI mode: Yields tokens as they arrive for real-time display.

        Args:
            messages: List of message dicts with 'role' and 'content'
            **kwargs: Additional parameters (temperature, max_tokens, etc.)

        Yields:
            Generated tokens (strings)
            
        Raises:
            RuntimeError: If streaming fails
        """
        client = await self._get_client()

        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": True,  # Enable streaming
            **kwargs
        }

        try:
            async with client.stream("POST", "/chat/completions", json=payload) as response:
                response.raise_for_status()
                
                async for line in response.aiter_lines():
                    # Skip empty lines and DONE marker
                    if not line.strip() or line == "data: [DONE]":
                        continue
                    
                    # Parse SSE data
                    if line.startswith("data: "):
                        chunk_data = line[6:]  # Remove "data: " prefix
                        try:
                            chunk = json.loads(chunk_data)
                            # Extract token content
                            choices = chunk.get("choices", [])
                            if choices and len(choices) > 0:
                                delta = choices[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    yield content
                        except json.JSONDecodeError:
                            logger.warning(f"Failed to parse chunk: {chunk_data}")
                            continue
                            
        except httpx.HTTPError as e:
            logger.error(f"Streaming chat API error: {e}")
            raise RuntimeError(f"LLM streaming chat completion failed: {e}")
    
    async def close(self) -> None:
        """Close the client."""
        if self._client:
            await self._client.aclose()
            self._client = None
    
    @classmethod
    def from_config(cls, config: Dict[str, Any]) -> "OpenAIProvider":
        """
        Create provider from configuration.
        
        Args:
            config: Configuration dictionary
            
        Returns:
            Configured provider instance
        """
        return cls(
            model_name=config.get("model_name", "gpt-4o"),
            base_url=config.get("base_url", "https://api.openai.com/v1"),
            api_key=config.get("api_key"),
            **config.get("params", {})
        )

"""
Base Storage Backend Interface

Abstract base class for all storage backends.
"""

from abc import ABC, abstractmethod
from typing import Any, Optional, Dict, List
import asyncio


class StorageBackend(ABC):
    """Abstract base class for storage backends."""
    
    @abstractmethod
    async def get(self, key: str) -> Optional[bytes]:
        """
        Get value by key.
        
        Args:
            key: Storage key
            
        Returns:
            Value as bytes or None if not found
        """
        pass
    
    @abstractmethod
    async def set(self, key: str, value: bytes, ttl: Optional[int] = None) -> None:
        """
        Set value by key.
        
        Args:
            key: Storage key
            value: Value to store
            ttl: Optional time-to-live in seconds
        """
        pass
    
    @abstractmethod
    async def delete(self, key: str) -> None:
        """
        Delete value by key.
        
        Args:
            key: Storage key
        """
        pass
    
    @abstractmethod
    async def exists(self, key: str) -> bool:
        """
        Check if key exists.
        
        Args:
            key: Storage key
            
        Returns:
            True if key exists
        """
        pass
    
    @abstractmethod
    async def list_keys(self, pattern: str = "*") -> List[str]:
        """
        List keys matching pattern.
        
        Args:
            pattern: Glob pattern (e.g., "session:*")
            
        Returns:
            List of matching keys
        """
        pass
    
    @abstractmethod
    async def close(self) -> None:
        """Close the storage connection."""
        pass
    
    async def get_json(self, key: str) -> Optional[Dict[str, Any]]:
        """
        Get JSON-decoded value by key.
        
        Args:
            key: Storage key
            
        Returns:
            Decoded dictionary or None
        """
        data = await self.get(key)
        if data is None:
            return None
        import json
        return json.loads(data.decode('utf-8'))
    
    async def set_json(self, key: str, value: Dict[str, Any], ttl: Optional[int] = None) -> None:
        """
        Set JSON-encoded value by key.
        
        Args:
            key: Storage key
            value: Dictionary to store
            ttl: Optional time-to-live in seconds
        """
        import json
        data = json.dumps(value).encode('utf-8')
        await self.set(key, data, ttl)

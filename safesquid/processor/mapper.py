"""
Placeholder Mapper (Enhanced)

Enhanced version with PlaceholderContext support and optional persistence.
Backward compatible with the original API.
"""

import time
import threading
import asyncio
from typing import Dict, Optional, Any, List
from dataclasses import dataclass

from .context import PlaceholderContext


@dataclass
class MapperConfig:
    """Configuration for PlaceholderMapper."""
    default_ttl: int = 1800
    persistence_enabled: bool = False
    storage_backend: Optional[Any] = None  # StorageBackend instance
    max_memory_sessions: int = 100


class PlaceholderMapper:
    """
    Enhanced PlaceholderMapper with context support and optional persistence.
    
    Features:
    - Session-level isolation (prevent cross-session data leakage)
    - TTL-based automatic cleanup
    - Thread-safe operations
    - Optional persistence via storage backend
    - PlaceholderContext support for advanced features
    
    Backward Compatible:
    - Original API methods still work
    - Can be used as drop-in replacement
    """
    
    def __init__(self, config: Optional[MapperConfig] = None):
        """
        Initialize the mapper.
        
        Args:
            config: Mapper configuration
        """
        self.config = config or MapperConfig()
        self.default_ttl = self.config.default_ttl
        
        # In-memory context cache
        self._contexts: Dict[str, PlaceholderContext] = {}
        self._lock = threading.RLock()
        
        # Background cleanup
        self._cleanup_thread = threading.Thread(
            target=self._cleanup_loop, 
            daemon=True,
            name="PlaceholderMapper-Cleanup"
        )
        self._cleanup_thread.start()
    
    def _get_or_create_context(self, session_id: str) -> PlaceholderContext:
        """Get or create context for a session."""
        with self._lock:
            if session_id not in self._contexts:
                self._contexts[session_id] = PlaceholderContext(
                    session_id=session_id,
                    expires_at=time.time() + self.default_ttl,
                )
            else:
                # Refresh expiration
                self._contexts[session_id].refresh(self.default_ttl)
            
            return self._contexts[session_id]
    
    def add_mapping(
        self, 
        session_id: str, 
        placeholder: str, 
        value: Any,
        category: str, 
        ttl: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Add a placeholder mapping.
        
        Args:
            session_id: Session identifier for isolation
            placeholder: Placeholder string (e.g., "[EMAIL:1]")
            value: Real value to map to
            category: Category of the value (e.g., "EMAIL")
            ttl: Time-to-live in seconds (optional)
            metadata: Optional additional metadata
        """
        ctx = self._get_or_create_context(session_id)
        
        # Update TTL if specified
        if ttl:
            ctx.refresh(ttl)
        
        ctx.add_mapping(placeholder, str(value), category, metadata)
        
        # Persist if enabled
        if self.config.persistence_enabled and self.config.storage_backend:
            asyncio.create_task(self._persist_context(session_id, ctx))
    
    def get_value(self, session_id: str, placeholder: str) -> Optional[str]:
        """
        Get the real value for a placeholder.
        
        Args:
            session_id: Session identifier
            placeholder: Placeholder string
            
        Returns:
            Real value or None if not found/expired
        """
        with self._lock:
            ctx = self._contexts.get(session_id)
            if not ctx:
                return None
            
            return ctx.get_value(placeholder)
    
    def get_mapping(
        self, 
        session_id: str, 
        placeholder: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get full mapping info for a placeholder.
        
        Args:
            session_id: Session identifier
            placeholder: Placeholder string
            
        Returns:
            Dict with 'value' and 'category' or None
        """
        with self._lock:
            ctx = self._contexts.get(session_id)
            if not ctx:
                return None
            
            entry = ctx.get_entry(placeholder)
            if not entry:
                return None
            
            return {
                "value": entry.value,
                "category": entry.category,
            }
    
    def restore_placeholders(self, session_id: str, text: str) -> str:
        """
        Restore placeholders in text to their real values.
        
        Args:
            session_id: Session identifier
            text: Text containing placeholders
            
        Returns:
            Text with placeholders replaced by real values
        """
        with self._lock:
            ctx = self._contexts.get(session_id)
            if not ctx:
                return text
            
            return ctx.restore(text)
    
    def remove_session(self, session_id: str) -> None:
        """
        Remove all mappings for a session.
        
        Args:
            session_id: Session identifier to remove
        """
        with self._lock:
            if session_id in self._contexts:
                del self._contexts[session_id]
    
    def clear(self) -> None:
        """Clear all mappings."""
        with self._lock:
            self._contexts.clear()
    
    def get_context(self, session_id: str) -> Optional[PlaceholderContext]:
        """
        Get the PlaceholderContext for a session.
        
        Args:
            session_id: Session identifier
            
        Returns:
            PlaceholderContext or None
        """
        with self._lock:
            return self._contexts.get(session_id)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about current mappings."""
        with self._lock:
            total_mappings = sum(
                len(ctx.mappings) for ctx in self._contexts.values()
            )
            
            category_counts: Dict[str, int] = {}
            for ctx in self._contexts.values():
                for entry in ctx.mappings.values():
                    category_counts[entry.category] = (
                        category_counts.get(entry.category, 0) + 1
                    )
            
            return {
                "sessions": len(self._contexts),
                "total_mappings": total_mappings,
                "category_counts": category_counts,
                "persistence_enabled": self.config.persistence_enabled,
            }
    
    def _cleanup_loop(self):
        """Background thread to clean up expired entries."""
        while True:
            time.sleep(60)  # Check every minute
            self._cleanup_expired()
    
    def _cleanup_expired(self) -> None:
        """Remove expired entries."""
        with self._lock:
            expired_sessions = [
                session_id for session_id, ctx in self._contexts.items()
                if ctx.is_expired()
            ]
            
            for session_id in expired_sessions:
                del self._contexts[session_id]
            
            if expired_sessions:
                print(f"Cleaned up {len(expired_sessions)} expired sessions")
    
    async def _persist_context(
        self, 
        session_id: str, 
        ctx: PlaceholderContext
    ) -> None:
        """Persist context to storage backend."""
        if not self.config.storage_backend:
            return
        
        try:
            key = f"placeholder:{session_id}"
            await self.config.storage_backend.set(
                key, 
                ctx.export(),
                ttl=int(ctx.expires_at - time.time()),
            )
        except Exception as e:
            print(f"Failed to persist context: {e}")
    
    async def load_context(self, session_id: str) -> Optional[PlaceholderContext]:
        """
        Load context from storage backend.
        
        Args:
            session_id: Session identifier
            
        Returns:
            Loaded PlaceholderContext or None
        """
        if not self.config.storage_backend:
            return None
        
        try:
            key = f"placeholder:{session_id}"
            data = await self.config.storage_backend.get(key)
            
            if data:
                ctx = PlaceholderContext.import_from(data)
                
                with self._lock:
                    self._contexts[session_id] = ctx
                
                return ctx
        except Exception as e:
            print(f"Failed to load context: {e}")
        
        return None
    
    async def close(self) -> None:
        """Close the mapper and cleanup resources."""
        # Cancel cleanup thread
        # Note: Thread will exit naturally when daemon thread
        
        # Close storage backend if present
        if self.config.storage_backend:
            await self.config.storage_backend.close()


# Backward compatibility - original PlaceholderEntry is now in context module
# Keep this alias for compatibility
PlaceholderEntry = PlaceholderContext

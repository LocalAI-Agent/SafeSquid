"""
Placeholder Mapper

Manages the mapping between placeholders and real values.
Stores mappings in memory with TTL-based cleanup.
"""

import time
import threading
from typing import Dict, Optional, Any
from dataclasses import dataclass, field


@dataclass
class PlaceholderEntry:
    """A placeholder mapping entry with TTL."""
    value: Any
    category: str
    session_id: str
    created_at: float
    ttl_seconds: int = 1800  # 30 minutes default
    
    def is_expired(self) -> bool:
        """Check if this entry has expired."""
        return time.time() > self.created_at + self.ttl_seconds


class PlaceholderMapper:
    """
    Manages placeholder mappings with session isolation and TTL.
    
    Features:
    - Session-level isolation (prevent cross-session data leakage)
    - TTL-based automatic cleanup
    - Thread-safe operations
    """
    
    def __init__(self, default_ttl: int = 1800):
        """
        Initialize the mapper.
        
        Args:
            default_ttl: Default time-to-live in seconds (default: 30 minutes)
        """
        self.default_ttl = default_ttl
        self._mappings: Dict[str, Dict[str, PlaceholderEntry]] = {}
        self._lock = threading.RLock()
        self._cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)
        self._cleanup_thread.start()
    
    def add_mapping(self, session_id: str, placeholder: str, value: Any, 
                    category: str, ttl: Optional[int] = None) -> None:
        """
        Add a placeholder mapping.
        
        Args:
            session_id: Session identifier for isolation
            placeholder: Placeholder string (e.g., "[EMAIL:1]")
            value: Real value to map to
            category: Category of the value (e.g., "EMAIL")
            ttl: Time-to-live in seconds (optional)
        """
        with self._lock:
            if session_id not in self._mappings:
                self._mappings[session_id] = {}
            
            self._mappings[session_id][placeholder] = PlaceholderEntry(
                value=value,
                category=category,
                session_id=session_id,
                created_at=time.time(),
                ttl_seconds=ttl or self.default_ttl
            )
    
    def get_value(self, session_id: str, placeholder: str) -> Optional[Any]:
        """
        Get the real value for a placeholder.
        
        Args:
            session_id: Session identifier
            placeholder: Placeholder string
            
        Returns:
            Real value or None if not found/expired
        """
        with self._lock:
            session_mappings = self._mappings.get(session_id)
            if not session_mappings:
                return None
            
            entry = session_mappings.get(placeholder)
            if not entry:
                return None
            
            if entry.is_expired():
                del session_mappings[placeholder]
                return None
            
            return entry.value
    
    def get_mapping(self, session_id: str, placeholder: str) -> Optional[Dict[str, Any]]:
        """
        Get full mapping info for a placeholder.
        
        Args:
            session_id: Session identifier
            placeholder: Placeholder string
            
        Returns:
            Dict with 'value' and 'category' or None
        """
        with self._lock:
            session_mappings = self._mappings.get(session_id)
            if not session_mappings:
                return None
            
            entry = session_mappings.get(placeholder)
            if not entry or entry.is_expired():
                if entry:
                    del session_mappings[placeholder]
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
            session_mappings = self._mappings.get(session_id)
            if not session_mappings:
                return text
            
            result = text
            # Sort by length (longest first) to avoid partial replacements
            sorted_placeholders = sorted(
                session_mappings.keys(),
                key=len,
                reverse=True
            )
            
            for placeholder in sorted_placeholders:
                entry = session_mappings[placeholder]
                if not entry.is_expired():
                    result = result.replace(placeholder, str(entry.value))
            
            return result
    
    def remove_session(self, session_id: str) -> None:
        """
        Remove all mappings for a session.
        
        Args:
            session_id: Session identifier to remove
        """
        with self._lock:
            if session_id in self._mappings:
                del self._mappings[session_id]
    
    def clear(self) -> None:
        """Clear all mappings."""
        with self._lock:
            self._mappings.clear()
    
    def _cleanup_loop(self):
        """Background thread to clean up expired entries."""
        while True:
            time.sleep(60)  # Check every minute
            self._cleanup_expired()
    
    def _cleanup_expired(self) -> None:
        """Remove expired entries."""
        with self._lock:
            empty_sessions = []
            
            for session_id, session_mappings in self._mappings.items():
                expired = [
                    ph for ph, entry in session_mappings.items()
                    if entry.is_expired()
                ]
                for ph in expired:
                    del session_mappings[ph]
                
                if not session_mappings:
                    empty_sessions.append(session_id)
            
            for session_id in empty_sessions:
                del self._mappings[session_id]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about current mappings."""
        with self._lock:
            total = sum(len(m) for m in self._mappings.values())
            return {
                "sessions": len(self._mappings),
                "total_mappings": total,
            }

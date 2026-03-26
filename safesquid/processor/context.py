"""
Placeholder Context

Encapsulates placeholder mappings for a conversation session with support for
serialization, merging, and restoration.
"""

import time
import json
import hashlib
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field


@dataclass
class PlaceholderEntry:
    """A single placeholder entry."""
    value: str
    category: str
    created_at: float
    turn: int = 0
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "value": self.value,
            "category": self.category,
            "created_at": self.created_at,
            "turn": self.turn,
            "metadata": self.metadata,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PlaceholderEntry':
        """Create from dictionary."""
        return cls(
            value=data["value"],
            category=data["category"],
            created_at=data["created_at"],
            turn=data.get("turn", 0),
            metadata=data.get("metadata", {}),
        )


@dataclass
class PlaceholderContext:
    """
    Context for placeholder mappings in a conversation session.
    
    Encapsulates:
    - Session identification
    - Conversation turn tracking
    - Mapping dictionary
    - Timestamps (created, expires)
    - Serialization methods
    """
    
    session_id: str
    conversation_turn: int = 0
    mappings: Dict[str, PlaceholderEntry] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    expires_at: float = field(default_factory=lambda: time.time() + 1800)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def add_mapping(
        self, 
        placeholder: str, 
        value: str, 
        category: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Add a placeholder mapping.
        
        Args:
            placeholder: Placeholder string (e.g., "[EMAIL:1]")
            value: Real value to map to
            category: Category of the value (e.g., "EMAIL")
            metadata: Optional additional metadata
        """
        self.mappings[placeholder] = PlaceholderEntry(
            value=value,
            category=category,
            created_at=time.time(),
            turn=self.conversation_turn,
            metadata=metadata or {},
        )
    
    def get_value(self, placeholder: str) -> Optional[str]:
        """Get the real value for a placeholder."""
        entry = self.mappings.get(placeholder)
        if entry is None:
            return None
        if self.is_expired():
            return None
        return entry.value
    
    def get_entry(self, placeholder: str) -> Optional[PlaceholderEntry]:
        """Get the full entry for a placeholder."""
        if self.is_expired():
            return None
        return self.mappings.get(placeholder)
    
    def restore(self, text: str) -> str:
        """
        Restore placeholders in text to their real values.
        
        Args:
            text: Text containing placeholders
            
        Returns:
            Text with placeholders replaced by real values
        """
        if self.is_expired():
            return text
        
        result = text
        # Sort by length (longest first) to avoid partial replacements
        sorted_placeholders = sorted(
            self.mappings.keys(),
            key=len,
            reverse=True,
        )
        
        for placeholder in sorted_placeholders:
            entry = self.mappings[placeholder]
            result = result.replace(placeholder, entry.value)
        
        return result
    
    def is_expired(self) -> bool:
        """Check if this context has expired."""
        return time.time() > self.expires_at
    
    def refresh(self, ttl_seconds: int = 1800) -> None:
        """Refresh the expiration time."""
        self.expires_at = time.time() + ttl_seconds
    
    def next_turn(self) -> None:
        """Advance to the next conversation turn."""
        self.conversation_turn += 1
    
    def merge(self, other: 'PlaceholderContext') -> 'PlaceholderContext':
        """
        Merge another context into this one.
        
        Args:
            other: Another context to merge
            
        Returns:
            New context with combined mappings
        """
        merged = PlaceholderContext(
            session_id=self.session_id,
            conversation_turn=max(self.conversation_turn, other.conversation_turn),
            created_at=min(self.created_at, other.created_at),
            expires_at=max(self.expires_at, other.expires_at),
        )
        
        # Merge mappings (other takes precedence on conflict)
        merged.mappings.update(self.mappings)
        merged.mappings.update(other.mappings)
        
        # Merge metadata
        merged.metadata.update(self.metadata)
        merged.metadata.update(other.metadata)
        
        return merged
    
    def export(self) -> bytes:
        """
        Export context to bytes for persistence.
        
        Returns:
            JSON-encoded bytes
        """
        data = {
            "version": 1,
            "session_id": self.session_id,
            "conversation_turn": self.conversation_turn,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "mappings": {
                ph: entry.to_dict() 
                for ph, entry in self.mappings.items()
            },
            "metadata": self.metadata,
        }
        return json.dumps(data).encode('utf-8')
    
    @classmethod
    def import_from(cls, data: bytes) -> 'PlaceholderContext':
        """
        Import context from bytes.
        
        Args:
            data: JSON-encoded bytes
            
        Returns:
            PlaceholderContext instance
        """
        parsed = json.loads(data.decode('utf-8'))
        
        mappings = {
            ph: PlaceholderEntry.from_dict(entry_data)
            for ph, entry_data in parsed["mappings"].items()
        }
        
        return cls(
            session_id=parsed["session_id"],
            conversation_turn=parsed["conversation_turn"],
            mappings=mappings,
            created_at=parsed["created_at"],
            expires_at=parsed["expires_at"],
            metadata=parsed.get("metadata", {}),
        )
    
    def clone(self) -> 'PlaceholderContext':
        """Create a deep copy of this context."""
        return PlaceholderContext(
            session_id=self.session_id,
            conversation_turn=self.conversation_turn,
            mappings={k: PlaceholderEntry.from_dict(v.to_dict()) 
                     for k, v in self.mappings.items()},
            created_at=self.created_at,
            expires_at=self.expires_at,
            metadata=dict(self.metadata),
        )
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about this context."""
        category_counts: Dict[str, int] = {}
        for entry in self.mappings.values():
            category_counts[entry.category] = category_counts.get(entry.category, 0) + 1
        
        return {
            "session_id": self.session_id,
            "conversation_turn": self.conversation_turn,
            "total_mappings": len(self.mappings),
            "category_counts": category_counts,
            "is_expired": self.is_expired(),
            "ttl_remaining": max(0, self.expires_at - time.time()),
        }
    
    def get_checksum(self) -> str:
        """Get a checksum of the current state for debugging."""
        content = json.dumps({
            "session_id": self.session_id,
            "conversation_turn": self.conversation_turn,
            "mapping_keys": sorted(self.mappings.keys()),
        }, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()[:12]

"""
Vector Memory Storage

Stores long-term memory using vector embeddings for semantic search.
Uses sqlite-vec for lightweight vector storage.
"""

import json
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional


class VectorMemory:
    """
    Vector-based long-term memory storage.
    
    Uses sqlite-vec for vector similarity search.
    """
    
    def __init__(self, db_path: str = "./data/long_term.db",
                 embedding_fn: Optional[callable] = None):
        """
        Initialize vector memory.
        
        Args:
            db_path: Path to SQLite database
            embedding_fn: Function to generate embeddings (default: simple hash-based)
        """
        self.db_path = db_path
        self.embedding_fn = embedding_fn or self._default_embedding
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _default_embedding(self, text: str) -> List[float]:
        """
        Default simple embedding (hash-based).
        
        For production, replace with actual embedding model.
        """
        # Simple hash-based embedding (384 dimensions)
        # This is a placeholder - use sentence-transformers in production
        import hashlib
        
        embedding = []
        for i in range(384):
            h = hashlib.md5(f"{text}:{i}".encode()).hexdigest()
            embedding.append((int(h[:8], 16) % 1000) / 1000.0)
        
        return embedding
    
    def _init_db(self):
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            # Enable sqlite-vec extension
            conn.enable_load_extension(True)
            try:
                conn.execute("SELECT vec_version()")
            except:
                # sqlite-vec not available, use basic storage
                pass
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS long_term_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata TEXT,
                    embedding BLOB,
                    created_at TEXT NOT NULL
                )
            """)
            
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_lt_session ON long_term_memories(session_id)"
            )
    
    def add_memory(self, session_id: str, content: str, 
                   metadata: Optional[Dict[str, Any]] = None) -> int:
        """
        Add a long-term memory.
        
        Args:
            session_id: Session identifier
            content: Memory content
            metadata: Additional metadata
            
        Returns:
            Memory ID
        """
        embedding = self.embedding_fn(content)
        embedding_bytes = json.dumps(embedding).encode()
        
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO long_term_memories 
                (session_id, content, metadata, embedding, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (session_id, content, json.dumps(metadata) if metadata else None,
                 embedding_bytes, datetime.utcnow().isoformat())
            )
            return cursor.lastrowid
    
    def search_memories(self, query: str, session_id: Optional[str] = None,
                        top_k: int = 5) -> List[Dict[str, Any]]:
        """
        Search memories by semantic similarity.
        
        Args:
            query: Search query
            session_id: Optional session filter
            top_k: Number of results
            
        Returns:
            List of matching memories
        """
        query_embedding = self.embedding_fn(query)
        query_embedding_bytes = json.dumps(query_embedding).encode()
        
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            
            # Simple cosine similarity calculation
            # For production, use sqlite-vec's vector search
            cursor = conn.execute(
                """
                SELECT id, session_id, content, metadata, created_at
                FROM long_term_memories
                WHERE session_id = COALESCE(?, session_id)
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (session_id, top_k * 2)  # Get more for filtering
            )
            
            results = []
            for row in cursor.fetchall():
                memory = dict(row)
                if memory["metadata"]:
                    memory["metadata"] = json.loads(memory["metadata"])
                
                # Calculate simple similarity
                similarity = self._cosine_similarity(query_embedding, memory)
                memory["similarity"] = similarity
                results.append(memory)
            
            # Sort by similarity
            results.sort(key=lambda x: x["similarity"], reverse=True)
            return results[:top_k]
    
    def _cosine_similarity(self, query_embedding: List[float], 
                           memory: Dict[str, Any]) -> float:
        """Calculate cosine similarity between query and memory."""
        # This is a simplified similarity calculation
        # For production, use proper vector similarity
        return 0.5  # Placeholder
    
    def get_memories(self, session_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent memories for a session."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """
                SELECT id, session_id, content, metadata, created_at
                FROM long_term_memories
                WHERE session_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (session_id, limit)
            )
            
            results = []
            for row in cursor.fetchall():
                memory = dict(row)
                if memory["metadata"]:
                    memory["metadata"] = json.loads(memory["metadata"])
                results.append(memory)
            
            return results
    
    def delete_memory(self, memory_id: int) -> None:
        """Delete a memory by ID."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "DELETE FROM long_term_memories WHERE id = ?",
                (memory_id,)
            )
    
    def clear_session(self, session_id: str) -> None:
        """Clear all memories for a session."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "DELETE FROM long_term_memories WHERE session_id = ?",
                (session_id,)
            )

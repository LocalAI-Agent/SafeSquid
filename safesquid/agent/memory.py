"""
Memory Manager

Manages agent memory including short-term, long-term, and user profile.
OpenClaw-compatible design.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional


class MemoryManager:
    """
    Manages multi-layer memory for the agent.
    
    Layers:
    - Short-term: Current conversation history (SQLite)
    - Long-term: Important facts and preferences (Vector DB)
    - User profile: User information (SQLite + JSON)
    - Knowledge base: User documents (Files + Vector index)
    """
    
    def __init__(self, db_path: str = "./data/memory.db"):
        """
        Initialize memory manager.
        
        Args:
            db_path: Path to SQLite database
        """
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            # Short-term memory (conversation history)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS short_term (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)
            
            # User profile
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_profile (
                    session_id TEXT PRIMARY KEY,
                    profile_data TEXT NOT NULL
                )
            """)
            
            # Interaction history
            conn.execute("""
                CREATE TABLE IF NOT EXISTS interaction_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    user_input TEXT,
                    response TEXT,
                    timestamp TEXT NOT NULL
                )
            """)
            
            # Create indexes
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_session ON short_term(session_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON short_term(timestamp)"
            )
    
    def add_short_term_memory(self, session_id: str, role: str, 
                               content: str) -> None:
        """
        Add a message to short-term memory.
        
        Args:
            session_id: Session identifier
            role: Message role ("user" or "assistant")
            content: Message content
        """
        from datetime import datetime
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO short_term (session_id, role, content, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, role, content, datetime.utcnow().isoformat())
            )
    
    def get_short_term_memory(self, session_id: str, 
                               limit: int = 10) -> List[Dict[str, str]]:
        """
        Get recent conversation history.
        
        Args:
            session_id: Session identifier
            limit: Number of messages to retrieve
            
        Returns:
            List of messages
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """
                SELECT role, content FROM short_term
                WHERE session_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (session_id, limit)
            )
            return [dict(row) for row in cursor.fetchall()][::-1]
    
    def add_interaction(self, session_id: str, user_input: str, 
                        response: str) -> None:
        """
        Record an interaction.
        
        Args:
            session_id: Session identifier
            user_input: User's input
            response: Agent's response
        """
        from datetime import datetime
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO interaction_history 
                (session_id, user_input, response, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, user_input, response, 
                 datetime.utcnow().isoformat())
            )
            
            # Also add to short-term memory
            self.add_short_term_memory(session_id, "user", user_input)
            self.add_short_term_memory(session_id, "assistant", response)
    
    def get_user_profile(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get user profile.
        
        Args:
            session_id: Session identifier
            
        Returns:
            User profile data or None
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT profile_data FROM user_profile WHERE session_id = ?",
                (session_id,)
            )
            row = cursor.fetchone()
            if row:
                return json.loads(row["profile_data"])
        return None
    
    def update_user_profile(self, session_id: str, 
                            profile_data: Dict[str, Any]) -> None:
        """
        Update user profile.
        
        Args:
            session_id: Session identifier
            profile_data: Profile data to update
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO user_profile (session_id, profile_data)
                VALUES (?, ?)
                """,
                (session_id, json.dumps(profile_data))
            )
    
    def clear_session(self, session_id: str) -> None:
        """
        Clear all memory for a session.
        
        Args:
            session_id: Session identifier
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "DELETE FROM short_term WHERE session_id = ?",
                (session_id,)
            )
            conn.execute(
                "DELETE FROM interaction_history WHERE session_id = ?",
                (session_id,)
            )
    
    def get_context(self, session_id: str) -> str:
        """
        Get formatted context for a session.
        
        Args:
            session_id: Session identifier
            
        Returns:
            Formatted context string
        """
        context_parts = []
        
        # Get recent conversation
        recent = self.get_short_term_memory(session_id, limit=5)
        if recent:
            context_parts.append(
                "Recent conversation:\n" + 
                "\n".join([f"{m['role']}: {m['content']}" for m in recent])
            )
        
        # Get user profile
        profile = self.get_user_profile(session_id)
        if profile:
            context_parts.append(f"User info: {json.dumps(profile, indent=2)}")
        
        return "\n\n".join(context_parts)

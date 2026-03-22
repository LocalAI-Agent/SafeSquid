"""
SQLite Memory Storage

Stores short-term memory, user profile, and interaction history.
"""

import json
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional


class SQLiteMemory:
    """
    SQLite-based memory storage.
    
    Tables:
    - short_term: Conversation history
    - user_profile: User information
    - interaction_history: All interactions
    - preferences: Learned preferences
    """
    
    def __init__(self, db_path: str = "./data/memory.db"):
        """
        Initialize SQLite memory.
        
        Args:
            db_path: Path to SQLite database
        """
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        """Initialize database schema."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS short_term (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    timestamp TEXT NOT NULL
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS user_profile (
                    session_id TEXT PRIMARY KEY,
                    profile_data TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS interaction_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    user_input TEXT,
                    response TEXT,
                    timestamp TEXT NOT NULL
                )
            """)
            
            conn.execute("""
                CREATE TABLE IF NOT EXISTS preferences (
                    session_id TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    count INTEGER DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (session_id, key)
                )
            """)
            
            # Indexes
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_st_session ON short_term(session_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ih_session ON interaction_history(session_id)"
            )
    
    # Short-term memory operations
    
    def add_message(self, session_id: str, role: str, content: str) -> None:
        """Add a message to short-term memory."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO short_term (session_id, role, content, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, role, content, datetime.utcnow().isoformat())
            )
    
    def get_messages(self, session_id: str, limit: int = 10) -> List[Dict[str, str]]:
        """Get recent messages for a session."""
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
    
    def clear_session(self, session_id: str) -> None:
        """Clear all data for a session."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM short_term WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM interaction_history WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM user_profile WHERE session_id = ?", (session_id,))
            conn.execute("DELETE FROM preferences WHERE session_id = ?", (session_id,))
    
    # User profile operations
    
    def get_profile(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Get user profile."""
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
    
    def update_profile(self, session_id: str, profile: Dict[str, Any]) -> None:
        """Update user profile."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO user_profile (session_id, profile_data, updated_at)
                VALUES (?, ?, ?)
                """,
                (session_id, json.dumps(profile), datetime.utcnow().isoformat())
            )
    
    # Interaction history operations
    
    def add_interaction(self, session_id: str, user_input: str, 
                        response: str) -> None:
        """Record an interaction."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO interaction_history 
                (session_id, user_input, response, timestamp)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, user_input, response, datetime.utcnow().isoformat())
            )
    
    def get_interactions(self, session_id: str, 
                         limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent interactions."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                """
                SELECT user_input, response, timestamp FROM interaction_history
                WHERE session_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
                """,
                (session_id, limit)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    # Preferences operations
    
    def get_preference(self, session_id: str, key: str) -> Optional[Any]:
        """Get a preference value."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT value FROM preferences WHERE session_id = ? AND key = ?",
                (session_id, key)
            )
            row = cursor.fetchone()
            if row:
                return json.loads(row[0])
        return None
    
    def update_preference(self, session_id: str, key: str, 
                          value: Any, increment: bool = False) -> None:
        """Update a preference."""
        with sqlite3.connect(self.db_path) as conn:
            if increment:
                conn.execute(
                    """
                    INSERT INTO preferences (session_id, key, value, count, updated_at)
                    VALUES (?, ?, ?, 1, ?)
                    ON CONFLICT(session_id, key) DO UPDATE SET
                    value = excluded.value,
                    count = count + 1,
                    updated_at = excluded.updated_at
                    """,
                    (session_id, key, json.dumps(value), datetime.utcnow().isoformat())
                )
            else:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO preferences 
                    (session_id, key, value, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (session_id, key, json.dumps(value), datetime.utcnow().isoformat())
                )

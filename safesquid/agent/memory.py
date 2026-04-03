"""
Memory Manager

Manages agent memory including short-term, long-term, and user profile.
OpenClaw-compatible design.
"""

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field


@dataclass
class SessionContext:
    """
    Complete context for a session.
    
    Contains all information needed for agent reasoning:
    - Conversation history
    - User profile
    - Task state
    - Linked session context
    """
    session_id: str
    conversation_history: List[Dict[str, str]] = field(default_factory=list)
    user_profile: Optional[Dict[str, Any]] = None
    task_state: Dict[str, Any] = field(default_factory=dict)
    linked_contexts: Dict[str, Any] = field(default_factory=dict)
    
    def to_prompt_context(self) -> str:
        """Convert to formatted prompt context string."""
        parts = []
        
        # Conversation history
        if self.conversation_history:
            parts.append("Recent conversation:")
            for msg in self.conversation_history[-5:]:
                parts.append(f"  {msg['role']}: {msg['content']}")
        
        # User profile
        if self.user_profile:
            parts.append("\nUser info:")
            parts.append(f"  {json.dumps(self.user_profile, indent=2)}")
        
        # Task state
        if self.task_state:
            parts.append("\nCurrent task:")
            parts.append(f"  Type: {self.task_state.get('task_type', 'general')}")
            parts.append(f"  Goal: {self.task_state.get('task_goal', 'N/A')}")
            parts.append(f"  Progress: {self.task_state.get('progress', 0)}%")
        
        return "\n".join(parts)


class MemoryManager:
    """
    Manages multi-layer memory for the agent.

    Layers:
    - Short-term: Current conversation history (SQLite)
    - Long-term: Important facts and preferences (Vector DB)
    - User profile: User information (SQLite + JSON)
    - Knowledge base: User documents (Files + Vector index)
    - Task state: Current task progress per session
    """

    def __init__(self, db_path: str = "./data/memory.db"):
        """
        Initialize memory manager.

        Args:
            db_path: Path to SQLite database
        """
        self.db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._task_state_cache: Dict[str, Dict[str, Any]] = {}
        self._init_db()

    def _init_db(self):
        """Initialize database schema with WAL mode for better concurrency."""
        with sqlite3.connect(self.db_path, timeout=30.0) as conn:
            # Enable WAL mode for better concurrency
            conn.execute("PRAGMA journal_mode=WAL")
            # Set busy timeout to 30 seconds
            conn.execute("PRAGMA busy_timeout=30000")
            # Increase cache size
            conn.execute("PRAGMA cache_size=-64000")
            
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

            # Task state per session
            conn.execute("""
                CREATE TABLE IF NOT EXISTS task_state (
                    session_id TEXT PRIMARY KEY,
                    task_data TEXT NOT NULL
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
        
        # Retry logic for database locking
        max_retries = 3
        for attempt in range(max_retries):
            try:
                with sqlite3.connect(self.db_path, timeout=30.0) as conn:
                    conn.execute("PRAGMA busy_timeout=30000")
                    conn.execute(
                        """
                        INSERT INTO short_term (session_id, role, content, timestamp)
                        VALUES (?, ?, ?, ?)
                        """,
                        (session_id, role, content, datetime.utcnow().isoformat())
                    )
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e) and attempt < max_retries - 1:
                    import time
                    time.sleep(0.1 * (attempt + 1))  # Exponential backoff
                else:
                    raise
    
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
        
        # Retry logic for database locking
        max_retries = 3
        for attempt in range(max_retries):
            try:
                with sqlite3.connect(self.db_path, timeout=30.0) as conn:
                    conn.execute("PRAGMA busy_timeout=30000")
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
                    timestamp = datetime.utcnow().isoformat()
                    conn.execute(
                        """
                        INSERT INTO short_term (session_id, role, content, timestamp)
                        VALUES (?, ?, ?, ?)
                        """,
                        (session_id, "user", user_input, timestamp)
                    )
                    conn.execute(
                        """
                        INSERT INTO short_term (session_id, role, content, timestamp)
                        VALUES (?, ?, ?, ?)
                        """,
                        (session_id, "assistant", response, timestamp)
                    )
                return
            except sqlite3.OperationalError as e:
                if "locked" in str(e) and attempt < max_retries - 1:
                    import time
                    time.sleep(0.1 * (attempt + 1))  # Exponential backoff
                else:
                    raise
    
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

    # Task state management methods

    def update_task_state(self, session_id: str, 
                          task_state: Dict[str, Any]) -> None:
        """
        Update task state for a session.

        Args:
            session_id: Session identifier
            task_state: Task state data to store
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO task_state (session_id, task_data)
                VALUES (?, ?)
                """,
                (session_id, json.dumps(task_state))
            )
        self._task_state_cache[session_id] = task_state

    def get_task_state(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get task state for a session.

        Args:
            session_id: Session identifier

        Returns:
            Task state data or None
        """
        # Check cache first
        if session_id in self._task_state_cache:
            return self._task_state_cache[session_id]

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT task_data FROM task_state WHERE session_id = ?",
                (session_id,)
            )
            row = cursor.fetchone()
            if row:
                task_state = json.loads(row["task_data"])
                self._task_state_cache[session_id] = task_state
                return task_state
        return None

    def get_session_context(self, session_id: str,
                            include_linked: bool = True) -> SessionContext:
        """
        Get complete session context for agent reasoning.

        Args:
            session_id: Session identifier
            include_linked: Whether to include linked session contexts

        Returns:
            Complete session context
        """
        return SessionContext(
            session_id=session_id,
            conversation_history=self.get_short_term_memory(session_id, limit=10),
            user_profile=self.get_user_profile(session_id),
            task_state=self.get_task_state(session_id) or {},
        )

    def clear_task_state(self, session_id: str) -> None:
        """
        Clear task state for a session.

        Args:
            session_id: Session identifier
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "DELETE FROM task_state WHERE session_id = ?",
                (session_id,)
            )
        self._task_state_cache.pop(session_id, None)

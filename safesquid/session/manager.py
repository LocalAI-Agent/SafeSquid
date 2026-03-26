"""
Session Manager

Manages user sessions with metadata, state, and lifecycle.
"""

import asyncio
import logging
import time
import uuid
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field
from enum import Enum


logger = logging.getLogger(__name__)


class SessionState(Enum):
    """Session states."""
    ACTIVE = "active"
    IDLE = "idle"
    PAUSED = "paused"
    CLOSED = "closed"


class SessionLinkType(Enum):
    """Types of session links."""
    PARENT = "parent"      # Parent session (spawned sub-sessions)
    CHILD = "child"        # Child session (spawned from parent)
    RELATED = "related"    # Related task session


class TaskContext:
    """Task context for a session."""
    
    def __init__(
        self,
        task_id: Optional[str] = None,
        task_type: str = "general",
        task_goal: str = "",
        subagent_assigned: Optional[str] = None,
        progress: int = 0,
        status: str = "pending",
    ):
        self.task_id = task_id or f"task_{uuid.uuid4().hex[:12]}"
        self.task_type = task_type
        self.task_goal = task_goal
        self.subagent_assigned = subagent_assigned
        self.progress = progress
        self.status = status
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "task_type": self.task_type,
            "task_goal": self.task_goal,
            "subagent_assigned": self.subagent_assigned,
            "progress": self.progress,
            "status": self.status,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'TaskContext':
        return cls(
            task_id=data.get("task_id"),
            task_type=data.get("task_type", "general"),
            task_goal=data.get("task_goal", ""),
            subagent_assigned=data.get("subagent_assigned"),
            progress=data.get("progress", 0),
            status=data.get("status", "pending"),
        )


@dataclass
class SessionLink:
    """Represents a link to another session."""
    session_id: str
    link_type: SessionLinkType
    created_at: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SessionConfig:
    """Configuration for session management."""
    idle_timeout_seconds: int = 1800  # 30 minutes
    max_sessions_per_user: int = 10
    enable_persistence: bool = False
    enable_session_linking: bool = True
    max_linked_sessions: int = 5


@dataclass
class Session:
    """Represents a user session."""
    session_id: str
    user_id: Optional[str] = None
    state: SessionState = SessionState.ACTIVE
    created_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)
    context: Dict[str, Any] = field(default_factory=dict)
    message_count: int = 0
    task_context: Optional[TaskContext] = None
    linked_sessions: List[SessionLink] = field(default_factory=list)
    
    def get_task_context(self) -> TaskContext:
        """Get or create task context for this session."""
        if self.task_context is None:
            self.task_context = TaskContext()
        return self.task_context
    
    def set_task_context(self, task_context: TaskContext) -> None:
        """Set task context for this session."""
        self.task_context = task_context
    
    def link_session(self, session_id: str, link_type: SessionLinkType, 
                     metadata: Optional[Dict[str, Any]] = None) -> None:
        """Link another session to this one."""
        self.linked_sessions.append(SessionLink(
            session_id=session_id,
            link_type=link_type,
            metadata=metadata or {},
        ))
    
    def get_linked_sessions(self, 
                           link_type: Optional[SessionLinkType] = None) -> List[str]:
        """Get list of linked session IDs."""
        if link_type:
            return [s.session_id for s in self.linked_sessions 
                    if s.link_type == link_type]
        return [s.session_id for s in self.linked_sessions]

    def is_expired(self, timeout_seconds: int) -> bool:
        """Check if session has expired due to inactivity."""
        return (time.time() - self.last_activity) > timeout_seconds

    def touch(self) -> None:
        """Update last activity time."""
        self.last_activity = time.time()

    def increment_message_count(self) -> None:
        """Increment message count."""
        self.message_count += 1

    def to_dict(self) -> Dict[str, Any]:
        """Convert session to dictionary."""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "state": self.state.value,
            "created_at": self.created_at,
            "last_activity": self.last_activity,
            "metadata": self.metadata,
            "context": self.context,
            "message_count": self.message_count,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Session':
        """Create session from dictionary."""
        return cls(
            session_id=data["session_id"],
            user_id=data.get("user_id"),
            state=SessionState(data.get("state", "active")),
            created_at=data.get("created_at", time.time()),
            last_activity=data.get("last_activity", time.time()),
            metadata=data.get("metadata", {}),
            context=data.get("context", {}),
            message_count=data.get("message_count", 0),
        )


class SessionManager:
    """
    Manages user sessions.

    Features:
    - Session creation and retrieval
    - Idle timeout detection
    - Session metadata storage
    - Concurrent access safety
    """

    def __init__(self, config: Optional[SessionConfig] = None):
        """
        Initialize session manager.

        Args:
            config: Session configuration
        """
        self.config = config or SessionConfig()
        self._sessions: Dict[str, Session] = {}
        self._user_sessions: Dict[str, List[str]] = {}  # user_id -> session_ids
        self._lock = asyncio.Lock()

    async def create_session(
        self,
        user_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Session:
        """
        Create a new session.

        Args:
            user_id: Optional user identifier
            metadata: Optional session metadata

        Returns:
            Created session
        """
        async with self._lock:
            session_id = self._generate_session_id()

            # Check user session limit
            if user_id:
                user_session_ids = self._user_sessions.get(user_id, [])
                if len(user_session_ids) >= self.config.max_sessions_per_user:
                    # Close oldest session
                    oldest_id = user_session_ids[0]
                    await self.close_session(oldest_id)

            session = Session(
                session_id=session_id,
                user_id=user_id,
                metadata=metadata or {},
            )

            self._sessions[session_id] = session

            if user_id:
                if user_id not in self._user_sessions:
                    self._user_sessions[user_id] = []
                self._user_sessions[user_id].append(session_id)

            logger.info(f"Created session {session_id} for user {user_id}")
            return session

    async def get_session(self, session_id: str) -> Optional[Session]:
        """
        Get a session by ID.

        Args:
            session_id: Session identifier

        Returns:
            Session or None if not found
        """
        async with self._lock:
            session = self._sessions.get(session_id)

            if session and session.is_expired(self.config.idle_timeout_seconds):
                logger.info(f"Session {session_id} expired")
                await self.close_session(session_id)
                return None

            if session:
                session.touch()

            return session

    async def update_session(
        self,
        session_id: str,
        metadata: Optional[Dict[str, Any]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """
        Update session data.

        Args:
            session_id: Session identifier
            metadata: Metadata to update
            context: Context to update

        Returns:
            True if updated, False if not found
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            if metadata:
                session.metadata.update(metadata)
            if context:
                session.context.update(context)

            session.touch()
            return True

    async def close_session(self, session_id: str) -> bool:
        """
        Close a session.

        Args:
            session_id: Session identifier

        Returns:
            True if closed, False if not found
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            session.state = SessionState.CLOSED

            # Remove from user sessions
            if session.user_id and session.user_id in self._user_sessions:
                user_sessions = self._user_sessions[session.user_id]
                if session_id in user_sessions:
                    user_sessions.remove(session_id)

            # Remove from sessions
            del self._sessions[session_id]

            logger.info(f"Closed session {session_id}")
            return True

    async def record_activity(self, session_id: str) -> bool:
        """
        Record activity in a session.

        Args:
            session_id: Session identifier

        Returns:
            True if recorded, False if not found
        """
        async with self._lock:
            session = self._sessions.get(session_id)
            if not session:
                return False

            session.touch()
            session.increment_message_count()
            session.state = SessionState.ACTIVE
            return True

    async def list_sessions(
        self,
        user_id: Optional[str] = None,
        state: Optional[SessionState] = None,
    ) -> List[Session]:
        """
        List sessions with optional filters.

        Args:
            user_id: Filter by user
            state: Filter by state

        Returns:
            List of matching sessions
        """
        async with self._lock:
            sessions = list(self._sessions.values())

            if user_id:
                sessions = [s for s in sessions if s.user_id == user_id]

            if state:
                sessions = [s for s in sessions if s.state == state]

            return sessions

    async def get_stats(self) -> Dict[str, Any]:
        """Get session statistics."""
        async with self._lock:
            active_count = sum(1 for s in self._sessions.values() if s.state == SessionState.ACTIVE)
            idle_count = sum(1 for s in self._sessions.values() if s.state == SessionState.IDLE)

            return {
                "total_sessions": len(self._sessions),
                "active_sessions": active_count,
                "idle_sessions": idle_count,
                "unique_users": len(self._user_sessions),
                "idle_timeout_seconds": self.config.idle_timeout_seconds,
            }

    def _generate_session_id(self) -> str:
        """Generate a unique session ID."""
        return f"sess_{uuid.uuid4().hex[:16]}"

    async def cleanup_expired(self) -> int:
        """
        Clean up expired sessions.

        Returns:
            Number of sessions closed
        """
        async with self._lock:
            expired = [
                session_id for session_id, session in self._sessions.items()
                if session.is_expired(self.config.idle_timeout_seconds)
            ]

            for session_id in expired:
                session = self._sessions[session_id]
                session.state = SessionState.CLOSED

                if session.user_id and session.user_id in self._user_sessions:
                    self._user_sessions[session.user_id].remove(session_id)

                del self._sessions[session_id]

            if expired:
                logger.info(f"Cleaned up {len(expired)} expired sessions")

            return len(expired)


# Global session manager instance
_default_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """Get the default session manager."""
    global _default_manager
    if _default_manager is None:
        _default_manager = SessionManager()
    return _default_manager


def create_session(
    user_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> asyncio.Task:
    """Create a session using the default manager."""
    return get_session_manager().create_session(user_id, metadata)


async def get_session(session_id: str) -> Optional[Session]:
    """Get a session using the default manager."""
    return await get_session_manager().get_session(session_id)

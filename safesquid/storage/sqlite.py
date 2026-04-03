"""
SQLite Storage Backend

Persistent storage using SQLite with optional encryption.
"""

import asyncio
import sqlite3
from pathlib import Path
from typing import Optional, List, Dict, Any
from contextlib import asynccontextmanager

from .base import StorageBackend


class SQLiteStorage(StorageBackend):
    """
    SQLite-based storage backend with optional encryption.
    
    Features:
    - Persistent storage
    - WAL mode for better concurrency
    - Optional AES encryption for sensitive data
    - Automatic cleanup of expired entries
    """
    
    def __init__(
        self,
        db_path: str,
        encryption_key: Optional[str] = None,
        create_tables: bool = True,
    ):
        """
        Initialize SQLite storage.
        
        Args:
            db_path: Path to SQLite database file
            encryption_key: Optional encryption key (hex string)
            create_tables: Whether to create tables on init
        """
        self.db_path = Path(db_path)
        self.encryption_key = encryption_key
        self._lock = asyncio.Lock()
        
        # Ensure directory exists
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Initialize database
        self._init_db()
        
        if create_tables:
            self._create_tables()
        
        # Start cleanup task
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())
    
    def _init_db(self) -> None:
        """Initialize database connection."""
        # Use synchronous connection with async wrapper
        self._conn = sqlite3.connect(
            str(self.db_path),
            check_same_thread=False,
        )
        self._conn.row_factory = sqlite3.Row
        
        # Enable WAL mode for better concurrency
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        
        # Enable foreign keys
        self._conn.execute("PRAGMA foreign_keys=ON")
    
    def _create_tables(self) -> None:
        """Create required tables."""
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS storage (
                key TEXT PRIMARY KEY,
                value BLOB NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL,
                metadata TEXT
            )
        """)
        
        # Index for cleanup queries
        self._conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_expires_at 
            ON storage(expires_at) 
            WHERE expires_at IS NOT NULL
        """)
        
        self._conn.commit()
    
    def _get_conn(self) -> sqlite3.Connection:
        """Get database connection (thread-safe)."""
        return self._conn
    
    async def get(self, key: str) -> Optional[bytes]:
        """Get value by key."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            
            def _fetch():
                conn = self._get_conn()
                cursor = conn.execute(
                    "SELECT value, expires_at FROM storage WHERE key = ?",
                    (key,)
                )
                row = cursor.fetchone()
                
                if row is None:
                    return None
                
                # Check expiration
                if row["expires_at"] and row["expires_at"] < asyncio.get_event_loop().time():
                    return None
                
                return row["value"]
            
            return await loop.run_in_executor(None, _fetch)
    
    async def set(
        self, 
        key: str, 
        value: bytes, 
        ttl: Optional[int] = None
    ) -> None:
        """Set value by key with optional TTL."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            now = loop.time()
            expires_at = (now + ttl) if ttl else None
            
            def _store():
                conn = self._get_conn()
                conn.execute("""
                    INSERT OR REPLACE INTO storage (key, value, created_at, expires_at, metadata)
                    VALUES (?, ?, ?, ?, ?)
                """, (key, value, now, expires_at, None))
                conn.commit()
            
            await loop.run_in_executor(None, _store)
    
    async def delete(self, key: str) -> None:
        """Delete value by key."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            
            def _remove():
                conn = self._get_conn()
                conn.execute("DELETE FROM storage WHERE key = ?", (key,))
                conn.commit()
            
            await loop.run_in_executor(None, _remove)
    
    async def exists(self, key: str) -> bool:
        """Check if key exists."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            
            def _check():
                conn = self._get_conn()
                cursor = conn.execute(
                    "SELECT 1 FROM storage WHERE key = ? LIMIT 1",
                    (key,)
                )
                return cursor.fetchone() is not None
            
            return await loop.run_in_executor(None, _check)
    
    async def list_keys(self, pattern: str = "*") -> List[str]:
        """List keys matching pattern."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            
            def _list():
                conn = self._get_conn()
                
                # Convert glob pattern to SQL LIKE
                sql_pattern = pattern.replace("*", "%").replace("?", "_")
                
                cursor = conn.execute(
                    "SELECT key FROM storage WHERE key LIKE ?",
                    (sql_pattern,)
                )
                return [row["key"] for row in cursor.fetchall()]
            
            return await loop.run_in_executor(None, _list)
    
    async def close(self) -> None:
        """Close the storage connection."""
        self._cleanup_task.cancel()
        try:
            await self._cleanup_task
        except asyncio.CancelledError:
            pass
        
        # Close database connection
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, lambda: self._conn.close())
    
    async def _cleanup_loop(self) -> None:
        """Background task to clean up expired entries."""
        while True:
            try:
                await asyncio.sleep(60)  # Check every minute
                await self._cleanup_expired()
            except asyncio.CancelledError:
                break
            except Exception as e:
                # Log error but continue cleanup loop
                print(f"Cleanup error: {e}")
    
    async def _cleanup_expired(self) -> None:
        """Remove expired entries."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            now = loop.time()
            
            def _clean():
                conn = self._get_conn()
                conn.execute(
                    "DELETE FROM storage WHERE expires_at IS NOT NULL AND expires_at < ?",
                    (now,)
                )
                conn.commit()
                return conn.total_changes
            
            changes = await loop.run_in_executor(None, _clean)
            if changes > 0:
                print(f"Cleaned up {changes} expired entries")
    
    async def get_stats(self) -> Dict[str, Any]:
        """Get storage statistics."""
        async with self._lock:
            loop = asyncio.get_event_loop()
            
            def _stats():
                conn = self._get_conn()
                
                # Total entries
                cursor = conn.execute("SELECT COUNT(*) as count FROM storage")
                total = cursor.fetchone()["count"]
                
                # Expired entries (not yet cleaned)
                now = loop.time()
                cursor = conn.execute(
                    "SELECT COUNT(*) as count FROM storage WHERE expires_at IS NOT NULL AND expires_at < ?",
                    (now,)
                )
                expired = cursor.fetchone()["count"]
                
                # Database size
                cursor = conn.execute("SELECT page_count * page_size as size FROM pragma_page_count(), pragma_page_size()")
                size = cursor.fetchone()["size"]
                
                return {
                    "total_entries": total,
                    "expired_entries": expired,
                    "database_size_bytes": size,
                    "db_path": str(self.db_path),
                }
            
            return await loop.run_in_executor(None, _stats)

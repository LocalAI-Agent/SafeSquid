"""
Audit Logger

Records all operations for traceability and compliance.
"""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


logger = logging.getLogger(__name__)


class AuditLogger:
    """
    Records audit logs for all operations.
    
    Features:
    - SQLite storage
    - Timestamped entries
    - Query and export capabilities
    """
    
    def __init__(self, db_path: Optional[str] = None):
        """
        Initialize the audit logger.
        
        Args:
            db_path: Path to SQLite database (default: ./data/audit.db)
        """
        self.db_path = db_path or "./data/audit.db"
        self._init_db()
    
    def _init_db(self):
        """Initialize the database schema."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    operation TEXT NOT NULL,
                    session_id TEXT,
                    details TEXT,
                    result TEXT
                )
            """)
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_timestamp ON audit_log(timestamp)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_session ON audit_log(session_id)"
            )
    
    def log(self, operation: str, session_id: Optional[str] = None,
            details: Optional[Dict[str, Any]] = None,
            result: Optional[str] = None) -> None:
        """
        Log an operation.
        
        Args:
            operation: Operation name (e.g., "sanitize", "execute_tool")
            session_id: Session identifier
            details: Operation details
            result: Operation result
        """
        timestamp = datetime.utcnow().isoformat()
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO audit_log (timestamp, operation, session_id, details, result)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    timestamp,
                    operation,
                    session_id,
                    json.dumps(details) if details else None,
                    result,
                )
            )
    
    def query(self, session_id: Optional[str] = None,
              operation: Optional[str] = None,
              start_time: Optional[datetime] = None,
              end_time: Optional[datetime] = None,
              limit: int = 100) -> list:
        """
        Query audit logs.
        
        Args:
            session_id: Filter by session
            operation: Filter by operation type
            start_time: Filter by start time
            end_time: Filter by end time
            limit: Maximum results to return
            
        Returns:
            List of log entries
        """
        query = "SELECT * FROM audit_log WHERE 1=1"
        params = []
        
        if session_id:
            query += " AND session_id = ?"
            params.append(session_id)
        
        if operation:
            query += " AND operation = ?"
            params.append(operation)
        
        if start_time:
            query += " AND timestamp >= ?"
            params.append(start_time.isoformat())
        
        if end_time:
            query += " AND timestamp <= ?"
            params.append(end_time.isoformat())
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]
    
    def export(self, output_path: str, session_id: Optional[str] = None) -> str:
        """
        Export audit logs to a file.
        
        Args:
            output_path: Output file path
            session_id: Optional session filter
            
        Returns:
            Path to exported file
        """
        logs = self.query(session_id=session_id, limit=10000)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            for log in logs:
                f.write(json.dumps(log) + "\n")
        
        return output_path
    
    def clear_old(self, days: int = 30) -> int:
        """
        Clear old audit logs.

        Args:
            days: Keep logs newer than this many days

        Returns:
            Number of deleted entries
        """
        cutoff = datetime.utcnow()
        cutoff = cutoff.replace(day=cutoff.day - days)

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "DELETE FROM audit_log WHERE timestamp < ?",
                (cutoff.isoformat(),)
            )
            deleted = cursor.rowcount

        logger.info(f"Cleared {deleted} audit logs older than {days} days")
        return deleted

    async def log_restoration(
        self,
        session_id: str,
        placeholder: str,
        tool: str,
    ) -> None:
        """
        Log a placeholder restoration operation.

        Args:
            session_id: Session identifier
            placeholder: Placeholder that was restored
            tool: Tool name where restoration occurred
        """
        self.log(
            operation="restoration",
            session_id=session_id,
            details={
                "placeholder": placeholder,
                "tool": tool,
            },
            result="success",
        )

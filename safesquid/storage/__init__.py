"""
Storage Layer for SafeSquid

Provides persistent storage for placeholder mappings and other data.
"""

from .base import StorageBackend
from .sqlite import SQLiteStorage

__all__ = [
    "StorageBackend",
    "SQLiteStorage",
]

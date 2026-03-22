"""
Memory System for Agent Framework.

Provides hybrid memory with:
- Short-term memory using Redis for session-based caching
- Long-term memory using Vector DB (Milvus) for semantic search
"""

import json
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

try:
    import redis.asyncio as aioredis
except ImportError:
    aioredis = None

try:
    from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
except ImportError:
    connections = None
    Collection = None
    FieldSchema = None
    CollectionSchema = None
    DataType = None
    utility = None


class MemoryMessage(BaseModel):
    """Memory message structure."""

    role: str = Field(..., description="Message role: user, assistant, system")
    content: str = Field(..., description="Message content")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Message timestamp")
    session_id: str = Field(..., description="Session ID")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Additional metadata")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for storage."""
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "session_id": self.session_id,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "MemoryMessage":
        """Create from dictionary."""
        if isinstance(data.get("timestamp"), str):
            data["timestamp"] = datetime.fromisoformat(data["timestamp"])
        return cls(**data)


class VectorDocument(BaseModel):
    """Vector database document."""

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Document ID")
    content: str = Field(..., description="Document content")
    embedding: List[float] = Field(default_factory=list, description="Vector embedding")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Document metadata")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Creation timestamp")


class ShortTermMemory:
    """
    Redis-based short-term memory for session caching.

    Provides fast access to recent conversation history with TTL support.
    """

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379",
        session_ttl: int = 3600,
        key_prefix: str = "safesquid:session",
    ):
        """
        Initialize short-term memory.

        Args:
            redis_url: Redis connection URL
            session_ttl: Session TTL in seconds (default: 1 hour)
            key_prefix: Redis key prefix
        """
        self.redis_url = redis_url
        self.session_ttl = session_ttl
        self.key_prefix = key_prefix
        self._redis: Optional[aioredis.Redis] = None

    async def connect(self) -> None:
        """Connect to Redis."""
        if aioredis is None:
            raise ImportError("redis package is required. Install with: pip install redis")
        if self._redis is None:
            self._redis = await aioredis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )

    async def close(self) -> None:
        """Close Redis connection."""
        if self._redis:
            await self._redis.close()
            self._redis = None

    def _session_key(self, session_id: str) -> str:
        """Generate Redis key for session."""
        return f"{self.key_prefix}:{session_id}:messages"

    def _meta_key(self, session_id: str) -> str:
        """Generate Redis key for session metadata."""
        return f"{self.key_prefix}:{session_id}:meta"

    async def add_message(self, session_id: str, message: MemoryMessage) -> None:
        """
        Add message to session history.

        Args:
            session_id: Session ID
            message: Message to add
        """
        if self._redis is None:
            await self.connect()

        key = self._session_key(session_id)
        message_data = json.dumps(message.to_dict())

        # Add to list
        await self._redis.rpush(key, message_data)

        # Set/update TTL
        await self._redis.expire(key, self.session_ttl)

        # Update metadata
        meta_key = self._meta_key(session_id)
        await self._redis.hset(
            meta_key,
            mapping={
                "last_updated": datetime.utcnow().isoformat(),
                "message_count": await self._redis.llen(key),
            },
        )
        await self._redis.expire(meta_key, self.session_ttl)

    async def get_messages(
        self,
        session_id: str,
        limit: int = 50,
        offset: int = 0,
    ) -> List[MemoryMessage]:
        """
        Get recent messages from session.

        Args:
            session_id: Session ID
            limit: Maximum number of messages
            offset: Offset for pagination

        Returns:
            List of messages
        """
        if self._redis is None:
            await self.connect()

        key = self._session_key(session_id)
        messages_data = await self._redis.lrange(key, offset, offset + limit - 1)

        messages = []
        for data in messages_data:
            if isinstance(data, str):
                messages.append(MemoryMessage.from_dict(json.loads(data)))
        return messages

    async def get_all_messages(self, session_id: str) -> List[MemoryMessage]:
        """
        Get all messages from session.

        Args:
            session_id: Session ID

        Returns:
            List of all messages
        """
        if self._redis is None:
            await self.connect()

        key = self._session_key(session_id)
        messages_data = await self._redis.lrange(key, 0, -1)

        messages = []
        for data in messages_data:
            if isinstance(data, str):
                messages.append(MemoryMessage.from_dict(json.loads(data)))
        return messages

    async def clear_session(self, session_id: str) -> None:
        """
        Clear session history.

        Args:
            session_id: Session ID
        """
        if self._redis is None:
            await self.connect()

        key = self._session_key(session_id)
        meta_key = self._meta_key(session_id)

        await self._redis.delete(key, meta_key)

    async def get_session_metadata(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        Get session metadata.

        Args:
            session_id: Session ID

        Returns:
            Session metadata or None if not found
        """
        if self._redis is None:
            await self.connect()

        meta_key = self._meta_key(session_id)
        meta = await self._redis.hgetall(meta_key)

        if not meta:
            return None

        return {
            "last_updated": datetime.fromisoformat(meta.get("last_updated", "")),
            "message_count": int(meta.get("message_count", 0)),
        }

    async def list_sessions(self) -> List[str]:
        """
        List all active session IDs.

        Returns:
            List of session IDs
        """
        if self._redis is None:
            await self.connect()

        pattern = f"{self.key_prefix}:*:meta"
        sessions = []

        async for key in self._redis.scan_iter(match=pattern):
            # Extract session ID from key
            parts = key.split(":")
            if len(parts) >= 3:
                sessions.append(parts[1])

        return sessions


class LongTermMemory:
    """
    Vector DB-based long-term memory for semantic search.

    Uses Milvus for storing and retrieving conversation embeddings.
    """

    DEFAULT_COLLECTION_NAME = "agent_memory"
    EMBEDDING_DIM = 1536  # OpenAI text-embedding-3-small dimension

    def __init__(
        self,
        milvus_uri: str = "http://localhost:19530",
        collection_name: str = DEFAULT_COLLECTION_NAME,
        embedding_dim: int = EMBEDDING_DIM,
        embedding_model: Optional[str] = None,
    ):
        """
        Initialize long-term memory.

        Args:
            milvus_uri: Milvus server URI
            collection_name: Vector collection name
            embedding_dim: Embedding dimension
            embedding_model: Embedding model name (for future use)
        """
        if connections is None:
            raise ImportError(
                "pymilvus package is required. Install with: pip install pymilvus"
            )

        self.milvus_uri = milvus_uri
        self.collection_name = collection_name
        self.embedding_dim = embedding_dim
        self.embedding_model = embedding_model
        self._collection: Optional[Collection] = None
        self._connected = False

    def _get_embedding(self, text: str) -> List[float]:
        """
        Get embedding for text.

        Currently returns a placeholder embedding. In production, this should
        use a real embedding model (OpenAI, local model, etc.).

        Args:
            text: Text to embed

        Returns:
            Embedding vector
        """
        # Placeholder: return zeros
        # In production, integrate with embedding API
        import hashlib

        # Generate deterministic pseudo-embedding based on text hash
        hash_bytes = hashlib.sha256(text.encode()).digest()
        embedding = [float(b) / 255.0 for b in hash_bytes[: self.embedding_dim]]
        return embedding

    async def connect(self) -> None:
        """Connect to Milvus and initialize collection."""
        if self._connected:
            return

        # Connect to Milvus
        connections.connect(uri=self.milvus_uri)

        # Create collection if not exists
        if not utility.has_collection(self.collection_name):
            fields = [
                FieldSchema(name="id", dtype=DataType.VARCHAR, max_length=64, is_primary=True),
                FieldSchema(
                    name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.embedding_dim
                ),
                FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
                FieldSchema(name="metadata", dtype=DataType.JSON),
                FieldSchema(name="created_at", dtype=DataType.INT64),
            ]

            schema = CollectionSchema(fields, "Agent long-term memory")
            self._collection = Collection(self.collection_name, schema)

            # Create index
            index_params = {
                "metric_type": "COSINE",
                "index_type": "HNSW",
                "params": {"M": 8, "efConstruction": 200},
            }
            self._collection.create_index("embedding", index_params)
        else:
            self._collection = Collection(self.collection_name)

        # Load collection to memory
        self._collection.load()
        self._connected = True

    async def close(self) -> None:
        """Close Milvus connection."""
        if self._connected:
            connections.disconnect("default")
            self._connected = False

    async def store(
        self,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        doc_id: Optional[str] = None,
    ) -> str:
        """
        Store content in vector memory.

        Args:
            content: Content to store
            metadata: Associated metadata
            doc_id: Optional document ID (auto-generated if not provided)

        Returns:
            Document ID
        """
        if not self._connected:
            await self.connect()

        doc_id = doc_id or str(uuid.uuid4())
        embedding = self._get_embedding(content)

        entity = {
            "id": doc_id,
            "embedding": embedding,
            "content": content,
            "metadata": metadata or {},
            "created_at": int(datetime.utcnow().timestamp()),
        }

        self._collection.insert([entity])
        return doc_id

    async def search(
        self,
        query: str,
        limit: int = 5,
        filter_expr: Optional[str] = None,
        score_threshold: float = 0.5,
    ) -> List[VectorDocument]:
        """
        Search vector memory.

        Args:
            query: Search query
            limit: Max results
            filter_expr: Optional filter expression
            score_threshold: Minimum similarity score

        Returns:
            List of matching documents
        """
        if not self._connected:
            await self.connect()

        query_embedding = self._get_embedding(query)

        search_params = {"metric_type": "COSINE", "params": {"ef": 100}}

        results = self._collection.search(
            data=[query_embedding],
            anns_field="embedding",
            param=search_params,
            limit=limit,
            expr=filter_expr,
            output_fields=["id", "content", "metadata", "created_at"],
        )

        documents = []
        for hits in results:
            for hit in hits:
                if hit.score >= score_threshold:
                    documents.append(
                        VectorDocument(
                            id=hit.entity.get("id"),
                            content=hit.entity.get("content"),
                            metadata=hit.entity.get("metadata", {}),
                            created_at=datetime.fromtimestamp(
                                hit.entity.get("created_at", 0)
                            ),
                        )
                    )

        return documents

    async def delete(self, doc_id: str) -> None:
        """
        Delete document by ID.

        Args:
            doc_id: Document ID to delete
        """
        if not self._connected:
            await self.connect()

        self._collection.delete(expr=f'id == "{doc_id}"')

    async def delete_by_session(self, session_id: str) -> None:
        """
        Delete all documents for a session.

        Args:
            session_id: Session ID
        """
        if not self._connected:
            await self.connect()

        self._collection.delete(expr=f'metadata["session_id"] == "{session_id}"')

    async def count(self) -> int:
        """Get total document count."""
        if not self._connected:
            await self.connect()

        return self._collection.num_entities


class HybridMemory:
    """
    Combined short-term and long-term memory system.

    Provides unified access to both session-based cache and vector storage.
    """

    def __init__(
        self,
        short_term: Optional[ShortTermMemory] = None,
        long_term: Optional[LongTermMemory] = None,
        auto_store_to_long_term: bool = True,
        long_term_threshold: int = 10,
    ):
        """
        Initialize hybrid memory system.

        Args:
            short_term: Short-term memory instance
            long_term: Long-term memory instance
            auto_store_to_long_term: Whether to auto-store to long-term memory
            long_term_threshold: Message count threshold for auto-storage
        """
        self.short_term = short_term or ShortTermMemory()
        self.long_term = long_term or LongTermMemory()
        self.auto_store_to_long_term = auto_store_to_long_term
        self.long_term_threshold = long_term_threshold
        self._message_counts: Dict[str, int] = {}

    async def connect(self) -> None:
        """Connect to both memory systems."""
        await self.short_term.connect()
        await self.long_term.connect()

    async def close(self) -> None:
        """Close both memory systems."""
        await self.short_term.close()
        await self.long_term.close()

    async def add_conversation(
        self,
        session_id: str,
        user_input: str,
        assistant_response: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Add conversation to both memory systems.

        Args:
            session_id: Session ID
            user_input: User input
            assistant_response: Assistant response
            metadata: Optional metadata
        """
        now = datetime.utcnow()

        # Add to short-term memory
        user_msg = MemoryMessage(
            role="user",
            content=user_input,
            session_id=session_id,
            timestamp=now,
            metadata=metadata,
        )
        assistant_msg = MemoryMessage(
            role="assistant",
            content=assistant_response,
            session_id=session_id,
            timestamp=now,
            metadata=metadata,
        )

        await self.short_term.add_message(session_id, user_msg)
        await self.short_term.add_message(session_id, assistant_msg)

        # Track message count for auto-storage
        self._message_counts[session_id] = self._message_counts.get(session_id, 0) + 2

        # Auto-store to long-term memory if threshold reached
        if self.auto_store_to_long_term and self._message_counts[session_id] >= self.long_term_threshold:
            await self._store_to_long_term(session_id, user_input, assistant_response, metadata)
            self._message_counts[session_id] = 0

    async def _store_to_long_term(
        self,
        session_id: str,
        user_input: str,
        assistant_response: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Store conversation to long-term memory."""
        content = f"User: {user_input}\nAssistant: {assistant_response}"
        doc_metadata = {
            "session_id": session_id,
            "type": "conversation",
            **(metadata or {}),
        }
        await self.long_term.store(content, doc_metadata)

    async def get_context(
        self,
        session_id: str,
        query: Optional[str] = None,
        limit: int = 20,
        include_long_term: bool = True,
    ) -> List[MemoryMessage]:
        """
        Get relevant context for current conversation.

        Args:
            session_id: Current session ID
            query: Optional query for long-term search
            limit: Max messages to return
            include_long_term: Whether to include long-term results

        Returns:
            List of relevant messages
        """
        # Get recent messages from short-term memory
        recent_messages = await self.short_term.get_messages(session_id, limit=limit)

        if not include_long_term or not query:
            return recent_messages

        # Search long-term memory for relevant context
        long_term_docs = await self.long_term.search(query, limit=5)

        # Convert long-term docs to messages
        for doc in long_term_docs:
            # Parse content back to messages
            content = doc.content
            if content.startswith("User: "):
                lines = content.split("\n", 1)
                if len(lines) == 2:
                    user_content = lines[0][6:]  # Remove "User: "
                    assistant_content = lines[1][12:] if lines[1].startswith("Assistant: ") else ""

                    recent_messages.append(
                        MemoryMessage(
                            role="user",
                            content=user_content,
                            session_id=session_id,
                            metadata=doc.metadata,
                        )
                    )
                    if assistant_content:
                        recent_messages.append(
                            MemoryMessage(
                                role="assistant",
                                content=assistant_content,
                                session_id=session_id,
                                metadata=doc.metadata,
                            )
                        )

        return recent_messages[-limit:]

    async def clear_session(self, session_id: str) -> None:
        """
        Clear all memory for a session.

        Args:
            session_id: Session ID
        """
        await self.short_term.clear_session(session_id)
        await self.long_term.delete_by_session(session_id)
        if session_id in self._message_counts:
            del self._message_counts[session_id]

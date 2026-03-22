"""
A2A (Agent-to-Agent) Protocol Types.

Defines the data structures for agent-to-agent communication
using JSON-RPC 2.0 over HTTP/SSE.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AgentCapability(BaseModel):
    """Agent capability definition."""

    name: str = Field(..., description="Capability name")
    description: str = Field(..., description="Capability description")
    input_schema: Dict[str, Any] = Field(
        default_factory=dict, description="Input parameter schema"
    )
    output_schema: Dict[str, Any] = Field(
        default_factory=dict, description="Output result schema"
    )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
        }


class A2ARequest(BaseModel):
    """A2A JSON-RPC request."""

    id: str = Field(..., description="Request ID")
    method: str = Field(..., description="Method name")
    params: Dict[str, Any] = Field(default_factory=dict, description="Method parameters")
    jsonrpc: str = Field(default="2.0", description="JSON-RPC version")

    @classmethod
    def create(
        cls,
        method: str,
        params: Dict[str, Any],
        request_id: Optional[str] = None,
    ) -> "A2ARequest":
        """
        Create a new request.

        Args:
            method: Method name
            params: Method parameters
            request_id: Optional request ID (auto-generated if not provided)

        Returns:
            New A2ARequest instance
        """
        import uuid
        return cls(
            id=request_id or str(uuid.uuid4()),
            method=method,
            params=params,
        )


class A2AResponse(BaseModel):
    """A2A JSON-RPC response."""

    id: str = Field(..., description="Response ID (matches request ID)")
    result: Optional[Any] = Field(default=None, description="Method result")
    error: Optional[Dict[str, Any]] = Field(default=None, description="Error object")
    jsonrpc: str = Field(default="2.0", description="JSON-RPC version")

    @classmethod
    def success(
        cls,
        request_id: str,
        result: Any,
    ) -> "A2AResponse":
        """
        Create a success response.

        Args:
            request_id: Original request ID
            result: Method result

        Returns:
            New A2AResponse instance
        """
        return cls(id=request_id, result=result)

    @classmethod
    def error(
        cls,
        request_id: str,
        code: int,
        message: str,
        data: Optional[Any] = None,
    ) -> "A2AResponse":
        """
        Create an error response.

        Args:
            request_id: Original request ID
            code: Error code
            message: Error message
            data: Optional error data

        Returns:
            New A2AResponse instance
        """
        error_obj = {"code": code, "message": message}
        if data is not None:
            error_obj["data"] = data
        return cls(id=request_id, error=error_obj)


class A2AError:
    """A2A error codes."""

    # Standard JSON-RPC error codes
    PARSE_ERROR = -32700
    INVALID_REQUEST = -32600
    METHOD_NOT_FOUND = -32601
    INVALID_PARAMS = -32602
    INTERNAL_ERROR = -32603

    # A2A specific error codes
    AGENT_UNAVAILABLE = -32000
    CAPABILITY_NOT_FOUND = -32001
    TASK_EXECUTION_FAILED = -32002
    TIMEOUT = -32003


class TaskStatus(str):
    """Task status enumeration."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskState(BaseModel):
    """Task state for tracking delegated tasks."""

    id: str = Field(..., description="Task ID")
    status: TaskStatus = Field(default=TaskStatus.PENDING, description="Task status")
    method: str = Field(..., description="Delegated method")
    params: Dict[str, Any] = Field(default_factory=dict, description="Task parameters")
    result: Optional[Any] = Field(default=None, description="Task result")
    error: Optional[str] = Field(default=None, description="Error message")
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Creation time")
    updated_at: datetime = Field(default_factory=datetime.utcnow, description="Last update time")
    agent_url: str = Field(..., description="Target agent URL")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "status": self.status,
            "method": self.method,
            "params": self.params,
            "result": self.result,
            "error": self.error,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "agent_url": self.agent_url,
        }


class DiscoveryResponse(BaseModel):
    """Agent discovery response."""

    agent_id: str = Field(..., description="Agent identifier")
    agent_name: str = Field(..., description="Agent name")
    capabilities: List[AgentCapability] = Field(
        default_factory=list, description="Available capabilities"
    )
    protocol_version: str = Field(default="1.0", description="A2A protocol version")
    endpoints: Dict[str, str] = Field(
        default_factory=dict, description="Agent endpoints"
    )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "capabilities": [c.to_dict() for c in self.capabilities],
            "protocol_version": self.protocol_version,
            "endpoints": self.endpoints,
        }

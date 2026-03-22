"""
MCP (Model Context Protocol) Types.

Defines data structures for MCP integration.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class MCPTool(BaseModel):
    """MCP tool definition."""

    name: str = Field(..., description="Tool name")
    description: str = Field(..., description="Tool description")
    input_schema: Dict[str, Any] = Field(
        default_factory=dict, description="JSON Schema for input parameters"
    )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }


class MCPResource(BaseModel):
    """MCP resource definition."""

    uri: str = Field(..., description="Resource URI")
    name: str = Field(..., description="Resource name")
    description: str = Field(default="", description="Resource description")
    mime_type: str = Field(default="text/plain", description="Resource MIME type")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "uri": self.uri,
            "name": self.name,
            "description": self.description,
            "mime_type": self.mime_type,
        }


class MCPPrompt(BaseModel):
    """MCP prompt definition."""

    name: str = Field(..., description="Prompt name")
    description: str = Field(default="", description="Prompt description")
    arguments: List[Dict[str, Any]] = Field(
        default_factory=list, description="Prompt arguments"
    )

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "description": self.description,
            "arguments": self.arguments,
        }


class MCPResult(BaseModel):
    """MCP tool execution result."""

    success: bool = Field(..., description="Whether execution succeeded")
    content: Optional[Any] = Field(default=None, description="Result content")
    error: Optional[str] = Field(default=None, description="Error message")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Metadata")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "success": self.success,
            "content": self.content,
            "error": self.error,
            "metadata": self.metadata,
        }

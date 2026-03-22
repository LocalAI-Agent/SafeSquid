"""
Tool Abstraction Layer.

Provides a unified interface for tools that can be called by the agent,
with support for validation, execution, and result handling.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ToolParameter(BaseModel):
    """Tool parameter definition."""

    name: str = Field(..., description="Parameter name")
    type: str = Field(..., description="Parameter type (string, integer, number, boolean, array, object)")
    description: str = Field(..., description="Parameter description")
    required: bool = Field(default=True, description="Whether parameter is required")
    default: Optional[Any] = Field(default=None, description="Default value")
    enum: Optional[List[Any]] = Field(default=None, description="Allowed values")

    def to_openai_schema(self) -> Dict[str, Any]:
        """Convert to OpenAI function calling schema."""
        schema = {
            "type": self.type,
            "description": self.description,
        }
        if self.enum:
            schema["enum"] = self.enum
        return schema


class ToolDefinition(BaseModel):
    """Tool definition."""

    name: str = Field(..., description="Tool name")
    description: str = Field(..., description="Tool description")
    parameters: List[ToolParameter] = Field(default_factory=list, description="Tool parameters")
    is_sensitive: bool = Field(default=False, description="Whether tool is sensitive")
    return_type: str = Field(default="any", description="Return type description")

    def to_openai_function(self) -> Dict[str, Any]:
        """Convert to OpenAI function calling format."""
        properties = {}
        required = []

        for param in self.parameters:
            properties[param.name] = param.to_openai_schema()
            if param.required:
                required.append(param.name)

        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        }

    def to_langchain_tool(self) -> Dict[str, Any]:
        """Convert to LangChain tool format."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": {
                    param.name: param.to_openai_schema()
                    for param in self.parameters
                },
                "required": [p.name for p in self.parameters if p.required],
            },
        }


class ToolResult(BaseModel):
    """Tool execution result."""

    success: bool = Field(..., description="Whether execution was successful")
    result: Any = Field(default=None, description="Execution result")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    metadata: Optional[Dict[str, Any]] = Field(default=None, description="Additional metadata")

    def __str__(self) -> str:
        """String representation."""
        if self.success:
            return str(self.result)
        return f"Error: {self.error}"


class Tool(ABC):
    """
    Base tool class.

    All tools must inherit from this class and implement the execute method.
    """

    def __init__(self, definition: ToolDefinition):
        """
        Initialize tool.

        Args:
            definition: Tool definition
        """
        self._definition = definition

    @property
    def name(self) -> str:
        """Get tool name."""
        return self._definition.name

    @property
    def definition(self) -> ToolDefinition:
        """Get tool definition."""
        return self._definition

    @property
    def is_sensitive(self) -> bool:
        """Check if tool is sensitive."""
        return self._definition.is_sensitive

    async def validate(self, params: Dict[str, Any]) -> bool:
        """
        Validate tool parameters.

        Args:
            params: Parameters to validate

        Returns:
            True if valid

        Raises:
            ValueError: If validation fails
        """
        # Check required parameters
        for param in self._definition.parameters:
            if param.required and param.name not in params:
                raise ValueError(f"Missing required parameter: {param.name}")

        # Check types
        for param_name, param_value in params.items():
            param_def = next(
                (p for p in self._definition.parameters if p.name == param_name),
                None,
            )
            if param_def:
                # Type validation
                expected_type = param_def.type
                if not self._validate_type(param_value, expected_type):
                    raise ValueError(
                        f"Parameter '{param_name}' should be {expected_type}, "
                        f"got {type(param_value).__name__}"
                    )

                # Enum validation
                if param_def.enum and param_value not in param_def.enum:
                    raise ValueError(
                        f"Parameter '{param_name}' should be one of {param_def.enum}"
                    )

        return True

    def _validate_type(self, value: Any, expected_type: str) -> bool:
        """
        Validate value type.

        Args:
            value: Value to check
            expected_type: Expected type string

        Returns:
            True if type matches
        """
        type_map = {
            "string": str,
            "integer": int,
            "number": (int, float),
            "boolean": bool,
            "array": (list, tuple),
            "object": dict,
        }

        expected = type_map.get(expected_type)
        if expected is None:
            return True  # Unknown type, skip validation

        return isinstance(value, expected)

    @abstractmethod
    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """
        Execute tool.

        Args:
            params: Tool parameters

        Returns:
            ToolResult with execution result
        """
        pass

    async def __call__(self, params: Dict[str, Any]) -> ToolResult:
        """Call tool with parameters."""
        await self.validate(params)
        return await self.execute(params)


class ToolRegistry:
    """
    Tool registry for managing available tools.

    Provides centralized registration and lookup of tools.
    """

    def __init__(self):
        """Initialize tool registry."""
        self._tools: Dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """
        Register a tool.

        Args:
            tool: Tool to register

        Raises:
            ValueError: If tool with same name already exists
        """
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered")
        self._tools[tool.name] = tool

    def unregister(self, tool_name: str) -> None:
        """
        Unregister a tool by name.

        Args:
            tool_name: Name of tool to unregister
        """
        if tool_name in self._tools:
            del self._tools[tool_name]

    def get(self, tool_name: str) -> Optional[Tool]:
        """
        Get tool by name.

        Args:
            tool_name: Tool name

        Returns:
            Tool instance or None
        """
        return self._tools.get(tool_name)

    def list_tools(self) -> List[ToolDefinition]:
        """
        List all registered tools.

        Returns:
            List of tool definitions
        """
        return [tool.definition for tool in self._tools.values()]

    def get_sensitive_tools(self) -> List[Tool]:
        """
        Get all sensitive tools.

        Returns:
            List of sensitive tools
        """
        return [tool for tool in self._tools.values() if tool.is_sensitive]

    def get_non_sensitive_tools(self) -> List[Tool]:
        """
        Get all non-sensitive tools.

        Returns:
            List of non-sensitive tools
        """
        return [tool for tool in self._tools.values() if not tool.is_sensitive]

    def get_tool_names(self) -> List[str]:
        """
        Get all registered tool names.

        Returns:
            List of tool names
        """
        return list(self._tools.keys())

    def to_openai_functions(self) -> List[Dict[str, Any]]:
        """
        Convert all tools to OpenAI function calling format.

        Returns:
            List of OpenAI function definitions
        """
        return [tool.definition.to_openai_function() for tool in self._tools.values()]

    def has_tool(self, tool_name: str) -> bool:
        """
        Check if a tool is registered.

        Args:
            tool_name: Tool name

        Returns:
            True if tool is registered
        """
        return tool_name in self._tools


class FunctionTool(Tool):
    """
    Tool wrapper for async functions.

    Allows converting async functions into tools.
    """

    def __init__(
        self,
        func,
        name: Optional[str] = None,
        description: Optional[str] = None,
        parameters: Optional[List[ToolParameter]] = None,
        is_sensitive: bool = False,
    ):
        """
        Initialize function tool.

        Args:
            func: Async function to wrap
            name: Tool name (auto-generated from function name if not provided)
            description: Tool description (from docstring if not provided)
            parameters: Tool parameters
            is_sensitive: Whether tool is sensitive
        """
        # Auto-generate name from function
        if name is None:
            name = func.__name__

        # Auto-generate description from docstring
        if description is None:
            description = func.__doc__ or "No description available"
            description = description.strip().split("\n")[0]

        # Default parameters if not provided
        if parameters is None:
            parameters = []

        definition = ToolDefinition(
            name=name,
            description=description,
            parameters=parameters,
            is_sensitive=is_sensitive,
        )

        super().__init__(definition)
        self._func = func

    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """Execute the wrapped function."""
        try:
            result = await self._func(**params)
            return ToolResult(success=True, result=result)
        except Exception as e:
            return ToolResult(success=False, error=str(e))


class SyncFunctionTool(Tool):
    """
    Tool wrapper for synchronous functions.

    Allows converting sync functions into tools.
    """

    def __init__(
        self,
        func,
        name: Optional[str] = None,
        description: Optional[str] = None,
        parameters: Optional[List[ToolParameter]] = None,
        is_sensitive: bool = False,
    ):
        """
        Initialize sync function tool.

        Args:
            func: Synchronous function to wrap
            name: Tool name
            description: Tool description
            parameters: Tool parameters
            is_sensitive: Whether tool is sensitive
        """
        if name is None:
            name = func.__name__

        if description is None:
            description = func.__doc__ or "No description available"
            description = description.strip().split("\n")[0]

        if parameters is None:
            parameters = []

        definition = ToolDefinition(
            name=name,
            description=description,
            parameters=parameters,
            is_sensitive=is_sensitive,
        )

        super().__init__(definition)
        self._func = func

    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """Execute the wrapped synchronous function."""
        try:
            import asyncio
            result = await asyncio.get_event_loop().run_in_executor(
                None, lambda: self._func(**params)
            )
            return ToolResult(success=True, result=result)
        except Exception as e:
            return ToolResult(success=False, error=str(e))

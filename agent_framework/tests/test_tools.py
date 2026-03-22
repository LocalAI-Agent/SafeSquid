"""
Tests for Tool System.
"""

import pytest

from agent_framework.agent.tools import (
    Tool,
    ToolDefinition,
    ToolParameter,
    ToolResult,
    ToolRegistry,
    FunctionTool,
)


class TestToolParameter:
    """Tests for ToolParameter."""

    def test_create_parameter(self):
        """Test creating a parameter."""
        param = ToolParameter(
            name="query",
            type="string",
            description="Search query",
            required=True,
        )
        assert param.name == "query"
        assert param.type == "string"
        assert param.required is True

    def test_parameter_with_default(self):
        """Test parameter with default value."""
        param = ToolParameter(
            name="limit",
            type="integer",
            description="Max results",
            required=False,
            default=10,
        )
        assert param.default == 10

    def test_parameter_with_enum(self):
        """Test parameter with enum values."""
        param = ToolParameter(
            name="units",
            type="string",
            description="Temperature units",
            enum=["metric", "imperial"],
        )
        assert param.enum == ["metric", "imperial"]

    def test_to_openai_schema(self):
        """Test conversion to OpenAI schema."""
        param = ToolParameter(
            name="query",
            type="string",
            description="Search query",
        )
        schema = param.to_openai_schema()
        assert schema["type"] == "string"
        assert schema["description"] == "Search query"


class TestToolDefinition:
    """Tests for ToolDefinition."""

    def test_create_definition(self):
        """Test creating a tool definition."""
        definition = ToolDefinition(
            name="search",
            description="Search the web",
            parameters=[
                ToolParameter(name="query", type="string", description="Search query"),
            ],
        )
        assert definition.name == "search"
        assert len(definition.parameters) == 1

    def test_to_openai_function(self):
        """Test conversion to OpenAI function format."""
        definition = ToolDefinition(
            name="calculate",
            description="Calculate expression",
            parameters=[
                ToolParameter(name="expr", type="string", description="Expression", required=True),
            ],
        )
        func = definition.to_openai_function()
        assert func["name"] == "calculate"
        assert "expr" in func["parameters"]["properties"]
        assert "expr" in func["parameters"]["required"]


class TestToolResult:
    """Tests for ToolResult."""

    def test_success_result(self):
        """Test successful result."""
        result = ToolResult(success=True, result={"data": "value"})
        assert result.success is True
        assert result.result == {"data": "value"}
        assert result.error is None

    def test_error_result(self):
        """Test error result."""
        result = ToolResult(success=False, error="Something went wrong")
        assert result.success is False
        assert result.error == "Something went wrong"


class MockTool(Tool):
    """Mock tool for testing."""

    def __init__(self):
        super().__init__(
            ToolDefinition(
                name="mock_tool",
                description="A mock tool",
                parameters=[
                    ToolParameter(name="value", type="string", description="Input value", required=True),
                ],
            )
        )

    async def execute(self, params: dict) -> ToolResult:
        """Execute mock operation."""
        value = params.get("value")
        return ToolResult(success=True, result=f"Processed: {value}")


class TestToolRegistry:
    """Tests for ToolRegistry."""

    def test_register_tool(self):
        """Test registering a tool."""
        registry = ToolRegistry()
        tool = MockTool()
        registry.register(tool)

        assert registry.has_tool("mock_tool")
        assert registry.get("mock_tool") == tool

    def test_unregister_tool(self):
        """Test unregistering a tool."""
        registry = ToolRegistry()
        tool = MockTool()
        registry.register(tool)
        registry.unregister("mock_tool")

        assert not registry.has_tool("mock_tool")

    def test_list_tools(self):
        """Test listing tools."""
        registry = ToolRegistry()
        registry.register(MockTool())

        tools = registry.list_tools()
        assert len(tools) == 1
        assert tools[0].name == "mock_tool"

    def test_register_duplicate_raises_error(self):
        """Test that registering duplicate raises error."""
        registry = ToolRegistry()
        tool = MockTool()
        registry.register(tool)

        with pytest.raises(ValueError):
            registry.register(tool)

    def test_get_sensitive_tools(self):
        """Test getting sensitive tools."""
        registry = ToolRegistry()

        sensitive_tool = MockTool()
        sensitive_tool._definition.is_sensitive = True

        registry.register(sensitive_tool)
        registry.register(MockTool())

        sensitive_tools = registry.get_sensitive_tools()
        assert len(sensitive_tools) == 1

    def test_to_openai_functions(self):
        """Test conversion to OpenAI functions."""
        registry = ToolRegistry()
        registry.register(MockTool())

        functions = registry.to_openai_functions()
        assert len(functions) == 1
        assert functions[0]["name"] == "mock_tool"


class TestFunctionTool:
    """Tests for FunctionTool."""

    @pytest.mark.asyncio
    async def test_function_tool(self):
        """Test wrapping async function."""
        async def greet(name: str) -> str:
            return f"Hello, {name}!"

        tool = FunctionTool(
            greet,
            name="greet",
            description="Greet someone",
            parameters=[
                ToolParameter(name="name", type="string", description="Person's name"),
            ],
        )

        result = await tool.execute({"name": "Alice"})
        assert result.success is True
        assert result.result == "Hello, Alice!"

    @pytest.mark.asyncio
    async def test_function_tool_error(self):
        """Test function tool error handling."""
        async def failing_func() -> str:
            raise ValueError("Test error")

        tool = FunctionTool(failing_func, name="fail", description="Failing function")

        result = await tool.execute({})
        assert result.success is False
        assert "Test error" in result.error

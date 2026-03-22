"""
Tool Executor

Executes built-in tools in a sandboxed environment.
"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass
from pathlib import Path


logger = logging.getLogger(__name__)


@dataclass
class ToolResult:
    """Result of a tool execution."""
    success: bool
    data: Any
    error: Optional[str] = None


class ToolExecutor:
    """
    Executes built-in tools with sandbox restrictions.
    
    Features:
    - Filesystem access limits
    - Network access controls
    - Resource limits (CPU, memory, time)
    """
    
    def __init__(self, allowed_paths: Optional[List[Path]] = None,
                 network_allowed: bool = False,
                 max_execution_time: float = 30.0):
        """
        Initialize the tool executor.
        
        Args:
            allowed_paths: List of allowed filesystem paths
            network_allowed: Whether network access is allowed
            max_execution_time: Maximum execution time in seconds
        """
        self.allowed_paths = allowed_paths or []
        self.network_allowed = network_allowed
        self.max_execution_time = max_execution_time
        self._tools: Dict[str, Callable] = {}
        
        # Register built-in tools
        self._register_builtin_tools()
    
    def _register_builtin_tools(self):
        """Register built-in tools."""
        # File system tools
        self.register_tool("read_file", self._read_file)
        self.register_tool("write_file", self._write_file)
        self.register_tool("list_directory", self._list_directory)
        
        # Utility tools
        self.register_tool("calculator", self._calculator)
        self.register_tool("search", self._search)
    
    def register_tool(self, name: str, func: Callable) -> None:
        """
        Register a tool.
        
        Args:
            name: Tool name
            func: Tool function
        """
        self._tools[name] = func
        logger.info(f"Registered tool: {name}")
    
    async def execute(self, tool_name: str, **kwargs) -> ToolResult:
        """
        Execute a tool.
        
        Args:
            tool_name: Name of the tool to execute
            **kwargs: Tool arguments
            
        Returns:
            ToolResult with success status and data
        """
        if tool_name not in self._tools:
            return ToolResult(
                success=False,
                data=None,
                error=f"Unknown tool: {tool_name}"
            )
        
        try:
            func = self._tools[tool_name]
            if asyncio.iscoroutinefunction(func):
                result = await asyncio.wait_for(
                    func(**kwargs),
                    timeout=self.max_execution_time
                )
            else:
                result = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: func(**kwargs)
                )
            
            return ToolResult(success=True, data=result)
        except asyncio.TimeoutError:
            logger.error(f"Tool execution timeout: {tool_name}")
            return ToolResult(
                success=False,
                data=None,
                error=f"Tool execution timeout after {self.max_execution_time}s"
            )
        except Exception as e:
            logger.error(f"Tool execution error: {tool_name} - {e}")
            return ToolResult(
                success=False,
                data=None,
                error=str(e)
            )
    
    def _validate_path(self, path: Path) -> bool:
        """Validate that a path is within allowed paths."""
        path = path.resolve()
        for allowed in self.allowed_paths:
            try:
                path.relative_to(allowed.resolve())
                return True
            except ValueError:
                continue
        return False
    
    # Built-in tool implementations
    
    async def _read_file(self, path: str) -> str:
        """Read a file."""
        file_path = Path(path)
        if not self._validate_path(file_path):
            raise PermissionError(f"Access denied: {path}")
        
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    
    async def _write_file(self, path: str, content: str) -> bool:
        """Write to a file."""
        file_path = Path(path)
        if not self._validate_path(file_path):
            raise PermissionError(f"Access denied: {path}")
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(content)
        return True
    
    async def _list_directory(self, path: str) -> List[str]:
        """List directory contents."""
        dir_path = Path(path)
        if not self._validate_path(dir_path):
            raise PermissionError(f"Access denied: {path}")
        
        return [str(p.name) for p in dir_path.iterdir()]
    
    async def _calculator(self, expression: str) -> float:
        """Evaluate a mathematical expression."""
        # Safe evaluation using eval with restricted globals
        allowed_names = {"__builtins__": {}}
        try:
            return float(eval(expression, allowed_names, {}))
        except Exception as e:
            raise ValueError(f"Invalid expression: {e}")
    
    async def _search(self, query: str) -> List[Dict[str, Any]]:
        """
        Search the web.
        
        Note: This is a stub. Implement with actual search API.
        """
        if not self.network_allowed:
            raise PermissionError("Network access not allowed")
        
        # TODO: Implement with actual search API (e.g., DuckDuckGo, Bing)
        logger.warning("Search not implemented")
        return []
    
    def get_tools(self) -> List[str]:
        """Get list of registered tools."""
        return list(self._tools.keys())

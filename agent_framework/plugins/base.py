"""
Plugin System.

Plugins allow extending agent functionality with custom code.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from agent_framework.agent.core import Agent
from agent_framework.agent.tools import Tool


class PluginMetadata(BaseModel):
    """Plugin metadata."""

    name: str = Field(..., description="Plugin name")
    version: str = Field(..., description="Plugin version")
    description: str = Field(default="", description="Plugin description")
    author: str = Field(default="", description="Plugin author")
    dependencies: List[str] = Field(default_factory=list, description="Plugin dependencies")
    homepage: Optional[str] = Field(default=None, description="Plugin homepage URL")


class Plugin(ABC):
    """
    Base plugin class.

    Plugins can register tools, skills, and hooks into the agent lifecycle.
    """

    metadata: PluginMetadata

    def __init__(self):
        """Initialize plugin."""
        self._agent: Optional["Agent"] = None
        self._tools: List[Tool] = []
        self._initialized = False

    @property
    def name(self) -> str:
        """Get plugin name."""
        return self.metadata.name

    @property
    def version(self) -> str:
        """Get plugin version."""
        return self.metadata.version

    async def on_load(self, agent: "Agent") -> None:
        """
        Called when plugin is loaded.

        Override this method to perform initialization.

        Args:
            agent: Agent instance
        """
        self._agent = agent
        self._initialized = True

    async def on_unload(self, agent: "Agent") -> None:
        """
        Called when plugin is unloaded.

        Override this method to perform cleanup.

        Args:
            agent: Agent instance
        """
        self._agent = None
        self._initialized = False

    def get_tools(self) -> List[Tool]:
        """
        Get tools provided by this plugin.

        Returns:
            List of tool instances
        """
        return self._tools

    def get_skills(self) -> List[Any]:
        """
        Get skills provided by this plugin.

        Returns:
            List of skill instances
        """
        # By default, return tools as skills
        return self._tools

    def register_tool(self, tool: Tool) -> None:
        """
        Register a tool with the plugin.

        Args:
            tool: Tool to register
        """
        self._tools.append(tool)

    async def on_before_run(self, input: str) -> str:
        """
        Hook called before agent runs.

        Args:
            input: User input

        Returns:
            Potentially modified input
        """
        return input

    async def on_after_run(self, input: str, output: str) -> str:
        """
        Hook called after agent runs.

        Args:
            input: User input
            output: Agent output

        Returns:
            Potentially modified output
        """
        return output


class PluginManager:
    """
    Plugin manager for loading and managing plugins.
    """

    def __init__(self):
        """Initialize plugin manager."""
        self._plugins: Dict[str, Plugin] = {}
        self._agent: Optional["Agent"] = None

    def set_agent(self, agent: "Agent") -> None:
        """
        Set the agent instance.

        Args:
            agent: Agent instance
        """
        self._agent = agent

    async def load_plugin(self, plugin: Plugin) -> None:
        """
        Load a plugin.

        Args:
            plugin: Plugin instance to load
        """
        if plugin.name in self._plugins:
            raise ValueError(f"Plugin '{plugin.name}' is already loaded")

        if self._agent:
            await plugin.on_load(self._agent)

        self._plugins[plugin.name] = plugin

        # Register tools from plugin
        if self._agent and hasattr(self._agent, "tool_registry"):
            for tool in plugin.get_tools():
                self._agent.tool_registry.register(tool)

    async def unload_plugin(self, name: str) -> None:
        """
        Unload a plugin by name.

        Args:
            name: Plugin name
        """
        if name not in self._plugins:
            raise ValueError(f"Plugin '{name}' not found")

        plugin = self._plugins[name]
        if self._agent:
            await plugin.on_unload(self._agent)

        del self._plugins[name]

    def get_plugin(self, name: str) -> Optional[Plugin]:
        """
        Get a plugin by name.

        Args:
            name: Plugin name

        Returns:
            Plugin instance or None
        """
        return self._plugins.get(name)

    def list_plugins(self) -> List[PluginMetadata]:
        """
        List all loaded plugins.

        Returns:
            List of plugin metadata
        """
        return [plugin.metadata for plugin in self._plugins.values()]

    def is_loaded(self, name: str) -> bool:
        """
        Check if a plugin is loaded.

        Args:
            name: Plugin name

        Returns:
            True if plugin is loaded
        """
        return name in self._plugins

"""
Skills System Base.

Skills are pre-built capabilities that extend agent functionality.
"""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Dict, List, Optional

from agent_framework.agent.tools import Tool, ToolDefinition, ToolParameter, ToolResult


class SkillCategory(str, Enum):
    """Skill category enumeration."""

    UTILITY = "utility"
    DATA_RETRIEVAL = "data_retrieval"
    COMMUNICATION = "communication"
    COMPUTATION = "computation"
    ANALYSIS = "analysis"
    PRODUCTIVITY = "productivity"
    ENTERTAINMENT = "entertainment"


class Skill(Tool, ABC):
    """
    Base skill class.

    Skills are specialized tools with categorization and metadata.
    """

    def __init__(
        self,
        name: str,
        description: str,
        category: SkillCategory,
        parameters: Optional[List[ToolParameter]] = None,
        is_sensitive: bool = False,
    ):
        """
        Initialize skill.

        Args:
            name: Skill name
            description: Skill description
            category: Skill category
            parameters: Skill parameters
            is_sensitive: Whether skill is sensitive
        """
        definition = ToolDefinition(
            name=name,
            description=description,
            parameters=parameters or [],
            is_sensitive=is_sensitive,
            return_type="any",
        )

        super().__init__(definition)
        self._category = category

    @property
    def category(self) -> SkillCategory:
        """Get skill category."""
        return self._category

    @abstractmethod
    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """
        Execute skill.

        Args:
            params: Skill parameters

        Returns:
            ToolResult with execution result
        """
        pass

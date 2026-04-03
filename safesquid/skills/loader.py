"""
Skills System

Loads and manages skills (built-in, community, user-created).
"""

import os
import logging
import importlib.util
import yaml
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field


logger = logging.getLogger(__name__)


@dataclass
class SkillManifest:
    """Skill definition from SKILL.md."""
    name: str
    description: str
    version: str = "1.0.0"
    author: str = "Unknown"
    permissions: List[str] = field(default_factory=list)
    tools: List[Dict[str, Any]] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SkillManifest':
        """Create manifest from dictionary."""
        return cls(
            name=data.get("name", "unknown"),
            description=data.get("description", ""),
            version=data.get("version", "1.0.0"),
            author=data.get("author", "Unknown"),
            permissions=data.get("permissions", []),
            tools=data.get("tools", []),
            dependencies=data.get("dependencies", []),
        )

    @classmethod
    def from_yaml(cls, yaml_path: Path) -> Optional['SkillManifest']:
        """Load manifest from YAML file."""
        try:
            with open(yaml_path, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
            return cls.from_dict(data)
        except Exception as e:
            logger.error(f"Failed to load skill manifest: {e}")
            return None


@dataclass
class Skill:
    """Represents a loaded skill."""
    manifest: SkillManifest
    path: Path
    module: Optional[Any] = None
    tools: Dict[str, Callable] = field(default_factory=dict)
    enabled: bool = True

    def get_tool(self, name: str) -> Optional[Callable]:
        """Get a tool by name."""
        return self.tools.get(name)

    def list_tools(self) -> List[str]:
        """List available tool names."""
        return list(self.tools.keys())


class SkillLoader:
    """
    Loads and manages skills from various sources.

    Supports:
    - Built-in skills (safesquid/skills/builtin/)
    - Community skills (safesquid/skills/community/)
    - User skills (skills/user/*/ or ~/.safesquid/skills/*/)
    """

    def __init__(self, skills_dirs: Optional[List[Path]] = None):
        """
        Initialize skill loader.

        Args:
            skills_dirs: Directories to search for skills
        """
        self.skills_dirs = skills_dirs or self._default_skills_dirs()
        self._skills: Dict[str, Skill] = {}

    def _default_skills_dirs(self) -> List[Path]:
        """Get default skill directoriesries."""
        base = Path(__file__).parent.parent

        dirs = [
            base / "skills" / "builtin",
            base / "skills" / "community",
            Path.home() / ".safesquid" / "skills",
        ]

        # Add current directory user skills
        if Path("skills/user").exists():
            dirs.append(Path("skills/user"))

        return dirs

    def discover(self) -> List[SkillManifest]:
        """
        Discover available skills.

        Returns:
            List of skill manifests
        """
        manifests = []

        for skills_dir in self.skills_dirs:
            if not skills_dir.exists():
                continue

            for skill_dir in skills_dir.iterdir():
                if not skill_dir.is_dir():
                    continue

                manifest_path = skill_dir / "SKILL.md"
                if not manifest_path.exists():
                    # Try YAML extension
                    manifest_path = skill_dir / "SKILL.yaml"

                if manifest_path.exists():
                    manifest = SkillManifest.from_yaml(manifest_path)
                    if manifest:
                        manifests.append(manifest)
                        logger.debug(f"Discovered skill: {manifest.name}")

        return manifests

    def load(self, skill_name: str) -> Optional[Skill]:
        """
        Load a skill by name.

        Args:
            skill_name: Name of skill to load

        Returns:
            Loaded skill or None
        """
        # Check if already loaded
        if skill_name in self._skills:
            return self._skills[skill_name]

        # Find skill directory
        skill_dir = self._find_skill_directory(skill_name)
        if not skill_dir:
            logger.error(f"Skill not found: {skill_name}")
            return None

        # Load manifest
        manifest_path = skill_dir / "SKILL.md"
        if not manifest_path.exists():
            manifest_path = skill_dir / "SKILL.yaml"

        manifest = SkillManifest.from_yaml(manifest_path)
        if not manifest:
            return None

        # Load skill module
        skill = Skill(
            manifest=manifest,
            path=skill_dir,
        )

        # Try to load execute.py if present
        execute_path = skill_dir / "execute.py"
        if execute_path.exists():
            module = self._load_module(skill_name, execute_path)
            if module:
                skill.module = module
                skill.tools = self._extract_tools(module, manifest.tools)

        self._skills[skill_name] = skill
        logger.info(f"Loaded skill: {skill_name}")

        return skill

    def load_all(self) -> List[Skill]:
        """
        Load all discovered skills.

        Returns:
            List of loaded skills
        """
        loaded = []

        for manifest in self.discover():
            skill = self.load(manifest.name)
            if skill:
                loaded.append(skill)

        return loaded

    def get_skill(self, name: str) -> Optional[Skill]:
        """Get a loaded skill by name."""
        return self._skills.get(name)

    def get_all_tools(self) -> Dict[str, Callable]:
        """
        Get all tools from all loaded skills.

        Returns:
            Dict mapping tool names to functions
        """
        all_tools = {}

        for skill in self._skills.values():
            if skill.enabled:
                all_tools.update(skill.tools)

        return all_tools

    def unload(self, skill_name: str) -> bool:
        """
        Unload a skill.

        Args:
            skill_name: Name of skill to unload

        Returns:
            True if unloaded, False if not found
        """
        if skill_name not in self._skills:
            return False

        del self._skills[skill_name]
        logger.info(f"Unloaded skill: {skill_name}")
        return True

    def enable(self, skill_name: str) -> bool:
        """Enable a skill."""
        skill = self._skills.get(skill_name)
        if not skill:
            return False
        skill.enabled = True
        return True

    def disable(self, skill_name: str) -> bool:
        """Disable a skill."""
        skill = self._skills.get(skill_name)
        if not skill:
            return False
        skill.enabled = False
        return True

    def _find_skill_directory(self, skill_name: str) -> Optional[Path]:
        """Find the directory for a skill."""
        for skills_dir in self.skills_dirs:
            if not skills_dir.exists():
                continue

            skill_dir = skills_dir / skill_name
            if skill_dir.exists() and skill_dir.is_dir():
                return skill_dir

        return None

    def _load_module(self, name: str, path: Path) -> Optional[Any]:
        """Load a Python module from path."""
        try:
            spec = importlib.util.spec_from_file_location(name, path)
            if not spec or not spec.loader:
                return None

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

        except Exception as e:
            logger.error(f"Failed to load skill module: {e}")
            return None

    def _extract_tools(
        self,
        module: Any,
        tool_defs: List[Dict[str, Any]],
    ) -> Dict[str, Callable]:
        """
        Extract tools from a module.

        Args:
            module: Loaded Python module
            tool_defs: Tool definitions from manifest

        Returns:
            Dict mapping tool names to functions
        """
        tools = {}

        for tool_def in tool_defs:
            tool_name = tool_def.get("name")
            func_name = tool_def.get("function", tool_name)

            if hasattr(module, func_name):
                func = getattr(module, func_name)
                if callable(func):
                    tools[tool_name] = func
                    logger.debug(f"Registered tool: {tool_name}")

        return tools


# Global skill loader instance
_default_loader: Optional[SkillLoader] = None


def get_skill_loader() -> SkillLoader:
    """Get the default skill loader."""
    global _default_loader
    if _default_loader is None:
        _default_loader = SkillLoader()
    return _default_loader


def discover_skills() -> List[SkillManifest]:
    """Discover available skills."""
    return get_skill_loader().discover()


def load_skill(name: str) -> Optional[Skill]:
    """Load a skill by name."""
    return get_skill_loader().load(name)


def load_all_skills() -> List[Skill]:
    """Load all discovered skills."""
    return get_skill_loader().load_all()


def get_all_tools() -> Dict[str, Callable]:
    """Get all tools from loaded skills."""
    return get_skill_loader().get_all_tools()

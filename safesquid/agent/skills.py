"""
Skills Loader

Loads skills from builtin, community, and user directories.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional


logger = logging.getLogger(__name__)


class SkillsLoader:
    """
    Loads and manages skills.
    
    Skill sources:
    - builtin: Built-in skills (schedule, email, notes)
    - community: Community skills (security reviewed)
    - user: User custom skills
    """
    
    def __init__(self, 
                 builtin_dir: Optional[Path] = None,
                 community_dir: Optional[Path] = None,
                 user_dir: Optional[Path] = None):
        """
        Initialize skills loader.
        
        Args:
            builtin_dir: Built-in skills directory
            community_dir: Community skills directory
            user_dir: User skills directory
        """
        self.builtin_dir = builtin_dir or Path(__file__).parent.parent / "skills" / "builtin"
        self.community_dir = community_dir or Path(__file__).parent.parent / "skills" / "community"
        self.user_dir = user_dir or Path(__file__).parent.parent / "skills" / "user"
        
        self._skills: Dict[str, Dict[str, Any]] = {}
    
    def load_all(self) -> Dict[str, Dict[str, Any]]:
        """
        Load all skills from all directories.
        
        Returns:
            Dictionary of skill name to skill definition
        """
        self._skills.clear()
        
        # Load from each directory
        for skill_dir in [self.builtin_dir, self.community_dir, self.user_dir]:
            if skill_dir.exists():
                self._load_skills_from_dir(skill_dir)
        
        logger.info(f"Loaded {len(self._skills)} skills")
        return self._skills
    
    def _load_skills_from_dir(self, directory: Path) -> None:
        """Load skills from a directory."""
        if not directory.exists():
            return
        
        for skill_folder in directory.iterdir():
            if not skill_folder.is_dir():
                continue
            
            skill_file = skill_folder / "SKILL.md"
            if skill_file.exists():
                try:
                    skill_def = self._parse_skill_file(skill_file)
                    if skill_def:
                        self._skills[skill_def["name"]] = skill_def
                        logger.info(f"Loaded skill: {skill_def['name']}")
                except Exception as e:
                    logger.error(f"Failed to load skill from {skill_folder}: {e}")
    
    def _parse_skill_file(self, path: Path) -> Optional[Dict[str, Any]]:
        """Parse a SKILL.md file."""
        import yaml
        
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Extract YAML frontmatter
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                yaml_content = parts[1]
                return yaml.safe_load(yaml_content)
        
        return None
    
    def get_skill(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get a skill by name.
        
        Args:
            name: Skill name
            
        Returns:
            Skill definition or None
        """
        return self._skills.get(name)
    
    def list_skills(self) -> List[str]:
        """
        List all loaded skills.
        
        Returns:
            List of skill names
        """
        return list(self._skills.keys())
    
    def get_skills_by_permission(self, permission: str) -> List[Dict[str, Any]]:
        """
        Get skills that require a specific permission.
        
        Args:
            permission: Permission name (e.g., "calendar:read")
            
        Returns:
            List of skill definitions
        """
        matching = []
        for skill in self._skills.values():
            permissions = skill.get("permissions", [])
            if permission in permissions:
                matching.append(skill)
        return matching

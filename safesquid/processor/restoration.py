"""
Restoration Module

Handles restoration of placeholders to their original values.
Used for restoring placeholders before sending to external services (MCP).
"""

import re
import logging
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass


logger = logging.getLogger(__name__)


@dataclass
class RestorationResult:
    """Result of a restoration operation."""
    text: str
    restored_count: int
    restored_placeholders: List[str]
    success: bool = True
    error: Optional[str] = None


class PlaceholderRestorer:
    """
    Restores placeholders to their original values.

    This is the inverse operation of sanitization.
    Used when calling external services that need the real values.
    """

    # Pattern to match placeholders like [EMAIL:1], [PHONE:2], etc.
    PLACEHOLDER_PATTERN = re.compile(r'\[([A-Z_]+):(\d+)\]')

    def __init__(self, mapper: Any):
        """
        Initialize the restorer.

        Args:
            mapper: PlaceholderMapper instance for looking up values
        """
        self.mapper = mapper

    def restore(
        self,
        session_id: str,
        text: str,
        require_all: bool = False,
    ) -> RestorationResult:
        """
        Restore all placeholders in text to their original values.

        Args:
            session_id: Session identifier for looking up mappings
            text: Text containing placeholders
            require_all: If True, fail if any placeholder cannot be restored

        Returns:
            RestorationResult with restored text and metadata
        """
        restored_placeholders = []
        restored_count = 0
        missing_placeholders = []

        def replace_placeholder(match: re.Match) -> str:
            nonlocal restored_count

            category = match.group(1)
            index = match.group(2)
            placeholder = match.group(0)  # Full match like [EMAIL:1]

            # Look up the value
            value = self.mapper.get_value(session_id, placeholder)

            if value is not None:
                restored_count += 1
                restored_placeholders.append(placeholder)
                return value
            else:
                missing_placeholders.append(placeholder)
                # Keep the placeholder if we can't restore it
                return placeholder

        result_text = self.PLACEHOLDER_PATTERN.sub(replace_placeholder, text)

        # Check if all placeholders were restored
        if require_all and missing_placeholders:
            return RestorationResult(
                text=result_text,
                restored_count=restored_count,
                restored_placeholders=restored_placeholders,
                success=False,
                error=f"Could not restore placeholders: {missing_placeholders}",
            )

        return RestorationResult(
            text=result_text,
            restored_count=restored_count,
            restored_placeholders=restored_placeholders,
            success=True,
        )

    def restore_selective(
        self,
        session_id: str,
        text: str,
        categories: Optional[List[str]] = None,
    ) -> RestorationResult:
        """
        Restore only placeholders of specific categories.

        Args:
            session_id: Session identifier
            text: Text containing placeholders
            categories: List of categories to restore (e.g., ["EMAIL", "PHONE"])

        Returns:
            RestorationResult
        """
        if categories is None:
            return self.restore(session_id, text)

        restored_placeholders = []
        restored_count = 0

        def replace_placeholder(match: re.Match) -> str:
            nonlocal restored_count

            category = match.group(1)
            index = match.group(2)
            placeholder = match.group(0)

            # Only restore if category matches
            if category in categories:
                value = self.mapper.get_value(session_id, placeholder)
                if value is not None:
                    restored_count += 1
                    restored_placeholders.append(placeholder)
                    return value

            return placeholder

        result_text = self.PLACEHOLDER_PATTERN.sub(replace_placeholder, text)

        return RestorationResult(
            text=result_text,
            restored_count=restored_count,
            restored_placeholders=restored_placeholders,
            success=True,
        )

    def find_placeholders(self, text: str) -> List[Tuple[str, str, int]]:
        """
        Find all placeholders in text without restoring them.

        Args:
            text: Text to search

        Returns:
            List of tuples: (placeholder, category, index)
        """
        matches = self.PLACEHOLDER_PATTERN.findall(text)
        return [
            (f"[{category}:{index}]", category, int(index))
            for category, index in matches
        ]

    def validate_placeholders(
        self,
        session_id: str,
        text: str,
    ) -> Tuple[bool, List[str]]:
        """
        Validate that all placeholders in text can be restored.

        Args:
            session_id: Session identifier
            text: Text to validate

        Returns:
            Tuple of (is_valid, list of missing placeholders)
        """
        placeholders = self.find_placeholders(text)
        missing = []

        for placeholder, category, index in placeholders:
            value = self.mapper.get_value(session_id, placeholder)
            if value is None:
                missing.append(placeholder)

        return len(missing) == 0, missing


class RestorationContext:
    """
    Context manager for temporary placeholder restoration.

    Useful when you need to restore placeholders for a specific operation
    and then re-sanitize the result.
    """

    def __init__(self, restorer: PlaceholderRestorer, session_id: str):
        """
        Initialize restoration context.

        Args:
            restorer: PlaceholderRestorer instance
            session_id: Session identifier
        """
        self.restorer = restorer
        self.session_id = session_id
        self._restored_text: Optional[str] = None
        self._original_text: Optional[str] = None
        self._restored_placeholders: List[str] = []

    def restore(self, text: str) -> str:
        """
        Restore placeholders in text.

        Args:
            text: Text with placeholders

        Returns:
            Text with placeholders restored
        """
        self._original_text = text
        result = self.restorer.restore(self.session_id, text)
        self._restored_text = result.text
        self._restored_placeholders = result.restored_placeholders
        return self._restored_text

    def get_restored(self) -> Optional[str]:
        """Get the restored text."""
        return self._restored_text

    def get_restored_placeholders(self) -> List[str]:
        """Get list of placeholders that were restored."""
        return self._restored_placeholders

    def re_sanitized(self, sanitized_text: str) -> str:
        """
        Re-sanitize text using the original placeholder mappings.

        This is useful when an external service returns text that includes
        the restored values - we want to replace them with placeholders again.

        Args:
            sanitized_text: Text that may contain restored values

        Returns:
            Text with placeholders re-inserted
        """
        if self._restored_text is None:
            return sanitized_text

        result = sanitized_text

        # Restore placeholders in reverse order (longest first to avoid partial replacements)
        sorted_placeholders = sorted(
            zip(self._restored_placeholders, self._get_restored_values()),
            key=lambda x: len(x[1]),
            reverse=True,
        )

        for placeholder, value in sorted_placeholders:
            if value:
                result = result.replace(value, placeholder)

        return result

    def _get_restored_values(self) -> List[Optional[str]]:
        """Get the values that were restored."""
        values = []
        for placeholder in self._restored_placeholders:
            values.append(self.restorer.mapper.get_value(self.session_id, placeholder))
        return values

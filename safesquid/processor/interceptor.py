"""
Interceptor Module

Intercepts and processes data flowing to/from external services (MCP).
Handles placeholder restoration before outbound calls and re-sanitization of inbound results.
"""

import logging
from typing import Any, Dict, List, Optional, Callable
from dataclasses import dataclass, field

from .sanitizer import Sanitizer
from .restoration import PlaceholderRestorer, RestorationResult


logger = logging.getLogger(__name__)


@dataclass
class InterceptorConfig:
    """Configuration for the interceptor."""
    restore_before_outbound: bool = True
    sanitize_inbound: bool = True
    log_operations: bool = True
    allowed_categories: Optional[List[str]] = None  # None = all allowed


@dataclass
class InterceptorContext:
    """Context for an interception operation."""
    session_id: str
    direction: str  # "outbound" or "inbound"
    service_name: str
    original_data: Any
    processed_data: Any = None
    restored_placeholders: List[str] = field(default_factory=list)
    sanitized_placeholders: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class ServiceInterceptor:
    """
    Intercepts data flowing to/from external services.

    Flow for outbound (to external service):
    1. Detect placeholders in request data
    2. Restore placeholders to real values
    3. Log the restoration
    4. Send to external service

    Flow for inbound (from external service):
    1. Receive response from external service
    2. Sanitize any new sensitive information
    3. Log the sanitization
    4. Return to internal processing
    """

    def __init__(
        self,
        sanitizer: Sanitizer,
        restorer: PlaceholderRestorer,
        config: Optional[InterceptorConfig] = None,
    ):
        """
        Initialize the interceptor.

        Args:
            sanitizer: Sanitizer instance for inbound sanitization
            restorer: PlaceholderRestorer instance for outbound restoration
            config: Interceptor configuration
        """
        self.sanitizer = sanitizer
        self.restorer = restorer
        self.config = config or InterceptorConfig()

    def intercept_outbound(
        self,
        session_id: str,
        data: Any,
        service_name: str = "unknown",
    ) -> InterceptorContext:
        """
        Intercept outbound data to external service.

        Args:
            session_id: Session identifier
            data: Data to send (may contain placeholders)
            service_name: Name of the external service

        Returns:
            InterceptorContext with processed data
        """
        ctx = InterceptorContext(
            session_id=session_id,
            direction="outbound",
            service_name=service_name,
            original_data=data,
        )

        if not self.config.restore_before_outbound:
            ctx.processed_data = data
            return ctx

        # Process based on data type
        if isinstance(data, str):
            ctx.processed_data = self._restore_string(session_id, data, ctx)
        elif isinstance(data, dict):
            ctx.processed_data = self._restore_dict(session_id, data, ctx)
        elif isinstance(data, list):
            ctx.processed_data = self._restore_list(session_id, data, ctx)
        else:
            ctx.processed_data = data

        if self.config.log_operations:
            logger.info(
                f"Outbound interception: {service_name}, "
                f"restored {len(ctx.restored_placeholders)} placeholders"
            )

        return ctx

    def intercept_inbound(
        self,
        session_id: str,
        data: Any,
        service_name: str = "unknown",
    ) -> InterceptorContext:
        """
        Intercept inbound data from external service.

        Args:
            session_id: Session identifier
            data: Data received (may contain new sensitive info)
            service_name: Name of the external service

        Returns:
            InterceptorContext with processed data
        """
        ctx = InterceptorContext(
            session_id=session_id,
            direction="inbound",
            service_name=service_name,
            original_data=data,
        )

        if not self.config.sanitize_inbound:
            ctx.processed_data = data
            return ctx

        # Process based on data type
        if isinstance(data, str):
            ctx.processed_data = self._sanitize_string(session_id, data, ctx)
        elif isinstance(data, dict):
            ctx.processed_data = self._sanitize_dict(session_id, data, ctx)
        elif isinstance(data, list):
            ctx.processed_data = self._sanitize_list(session_id, data, ctx)
        else:
            ctx.processed_data = data

        if self.config.log_operations:
            logger.info(
                f"Inbound interception: {service_name}, "
                f"sanitized {len(ctx.sanitized_placeholders)} new entities"
            )

        return ctx

    def _restore_string(
        self,
        session_id: str,
        text: str,
        ctx: InterceptorContext,
    ) -> str:
        """Restore placeholders in a string."""
        result = self.restorer.restore(session_id, text)
        ctx.restored_placeholders.extend(result.restored_placeholders)
        return result.text

    def _restore_dict(
        self,
        session_id: str,
        data: Dict[str, Any],
        ctx: InterceptorContext,
    ) -> Dict[str, Any]:
        """Restore placeholders in a dictionary."""
        result = {}
        for key, value in data.items():
            if isinstance(value, str):
                restored = self.restorer.restore(session_id, value)
                ctx.restored_placeholders.extend(restored.restored_placeholders)
                result[key] = restored.text
            elif isinstance(value, (dict, list)):
                result[key] = self._restore_generic(session_id, value, ctx)
            else:
                result[key] = value
        return result

    def _restore_list(
        self,
        session_id: str,
        data: List[Any],
        ctx: InterceptorContext,
    ) -> List[Any]:
        """Restore placeholders in a list."""
        return [self._restore_generic(session_id, item, ctx) for item in data]

    def _restore_generic(
        self,
        session_id: str,
        data: Any,
        ctx: InterceptorContext,
    ) -> Any:
        """Restore placeholders in any data type."""
        if isinstance(data, str):
            return self._restore_string(session_id, data, ctx)
        elif isinstance(data, dict):
            return self._restore_dict(session_id, data, ctx)
        elif isinstance(data, list):
            return self._restore_list(session_id, data, ctx)
        return data

    def _sanitize_string(
        self,
        session_id: str,
        text: str,
        ctx: InterceptorContext,
    ) -> str:
        """Sanitize a string (secondary sanitization)."""
        # Use secondary sanitization to detect new sensitive info
        sanitized, new_mapping = self.sanitizer.sanitize_output(text, {})

        # Note: For inbound, we don't store the mapping - just sanitize
        ctx.sanitized_placeholders.extend([
            ph for ph in new_mapping.keys()
        ])

        return sanitized

    def _sanitize_dict(
        self,
        session_id: str,
        data: Dict[str, Any],
        ctx: InterceptorContext,
    ) -> Dict[str, Any]:
        """Sanitize a dictionary."""
        result = {}
        for key, value in data.items():
            if isinstance(value, str):
                sanitized, new_mapping = self.sanitizer.sanitize_output(value, {})
                ctx.sanitized_placeholders.extend([
                    ph for ph in new_mapping.keys()
                ])
                result[key] = sanitized
            elif isinstance(value, (dict, list)):
                result[key] = self._sanitize_generic(session_id, value, ctx)
            else:
                result[key] = value
        return result

    def _sanitize_list(
        self,
        session_id: str,
        data: List[Any],
        ctx: InterceptorContext,
    ) -> List[Any]:
        """Sanitize a list."""
        return [self._sanitize_generic(session_id, item, ctx) for item in data]

    def _sanitize_generic(
        self,
        session_id: str,
        data: Any,
        ctx: InterceptorContext,
    ) -> Any:
        """Sanitize any data type."""
        if isinstance(data, str):
            return self._sanitize_string(session_id, data, ctx)
        elif isinstance(data, dict):
            return self._sanitize_dict(session_id, data, ctx)
        elif isinstance(data, list):
            return self._sanitize_list(session_id, data, ctx)
        return data


class MCPInterceptor(ServiceInterceptor):
    """
    Specialized interceptor for MCP (Model Context Protocol) services.

    Adds MCP-specific features like:
    - Tool call interception
    - Server-specific configuration
    - Audit logging
    """

    def __init__(
        self,
        sanitizer: Sanitizer,
        restorer: PlaceholderRestorer,
        audit_logger: Optional[Any] = None,
        config: Optional[InterceptorConfig] = None,
    ):
        """
        Initialize MCP interceptor.

        Args:
            sanitizer: Sanitizer instance
            restorer: PlaceholderRestorer instance
            audit_logger: Optional audit logger
            config: Interceptor configuration
        """
        super().__init__(sanitizer, restorer, config)
        self.audit_logger = audit_logger

    async def intercept_tool_call(
        self,
        session_id: str,
        server_name: str,
        tool_name: str,
        arguments: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Intercept a tool call before it's sent to MCP server.

        Args:
            session_id: Session identifier
            server_name: MCP server name
            tool_name: Tool name
            arguments: Tool arguments

        Returns:
            Processed arguments with placeholders restored
        """
        ctx = self.intercept_outbound(
            session_id=session_id,
            data=arguments,
            service_name=f"mcp:{server_name}:{tool_name}",
        )

        # Log to audit if enabled
        if self.audit_logger and ctx.restored_placeholders:
            await self.audit_logger.log_restoration(
                session_id=session_id,
                placeholder=", ".join(ctx.restored_placeholders),
                tool=f"mcp:{server_name}:{tool_name}",
            )

        return ctx.processed_data

    async def intercept_tool_result(
        self,
        session_id: str,
        server_name: str,
        tool_name: str,
        result: Any,
    ) -> Any:
        """
        Intercept tool result before returning to agent.

        Args:
            session_id: Session identifier
            server_name: MCP server name
            tool_name: Tool name
            result: Tool result

        Returns:
            Processed result with secondary sanitization
        """
        ctx = self.intercept_inbound(
            session_id=session_id,
            data=result,
            service_name=f"mcp:{server_name}:{tool_name}",
        )

        return ctx.processed_data

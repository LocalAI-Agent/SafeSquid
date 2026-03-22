"""
Sensitive Tool Executor.

This module handles execution of sensitive tools that require local processing
and should never be delegated to cloud-based agents.
"""

from enum import Enum
from typing import Any, Awaitable, Callable, Dict, List, Optional, Set

from pydantic import BaseModel, Field

from agent_framework.local.safety import LocalSafetyProcessor, SafetyScanResult


class SensitiveToolType(str, Enum):
    """Sensitive tool types."""

    EMAIL_SEND = "email_send"
    API_KEY_ACCESS = "api_key_access"
    PASSWORD_OPERATION = "password_operation"
    PAYMENT_PROCESS = "payment_process"
    FILE_ACCESS = "file_access"
    DATABASE_WRITE = "database_write"
    SYSTEM_COMMAND = "system_command"


class SensitiveToolResult(BaseModel):
    """Sensitive tool execution result."""

    success: bool = Field(..., description="Whether execution was successful")
    result: Any = Field(default=None, description="Execution result")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    requires_local_confirmation: bool = Field(
        default=False, description="Whether tool requires user confirmation"
    )


class SensitiveToolExecutor:
    """
    Executor for sensitive tools that must run locally.

    Sensitive tools include operations that:
    - Access credentials or API keys
    - Send communications (email, messages)
    - Modify data (database writes, file operations)
    - Execute system commands
    - Process payments

    These tools are never delegated to cloud agents and always execute
    in the local, trusted environment.
    """

    def __init__(self, safety_processor: LocalSafetyProcessor):
        """
        Initialize sensitive tool executor.

        Args:
            safety_processor: Local safety processor instance
        """
        self.safety_processor = safety_processor
        self._handlers: Dict[SensitiveToolType, Callable[..., Awaitable[SensitiveToolResult]]] = {}
        self._require_confirmation: Set[SensitiveToolType] = {
            SensitiveToolType.EMAIL_SEND,
            SensitiveToolType.PAYMENT_PROCESS,
            SensitiveToolType.DATABASE_WRITE,
            SensitiveToolType.SYSTEM_COMMAND,
        }

    def register_tool(
        self,
        tool_type: SensitiveToolType,
        handler: Callable[..., Awaitable[SensitiveToolResult]],
        require_confirmation: bool = False,
    ) -> None:
        """
        Register a sensitive tool handler.

        Args:
            tool_type: Type of sensitive tool
            handler: Async handler function
            require_confirmation: Whether to require user confirmation
        """
        self._handlers[tool_type] = handler
        if require_confirmation:
            self._require_confirmation.add(tool_type)
        elif tool_type in self._require_confirmation:
            self._require_confirmation.discard(tool_type)

    def unregister_tool(self, tool_type: SensitiveToolType) -> None:
        """
        Unregister a sensitive tool handler.

        Args:
            tool_type: Type of tool to unregister
        """
        if tool_type in self._handlers:
            del self._handlers[tool_type]

    def get_registered_tools(self) -> List[SensitiveToolType]:
        """Get list of registered sensitive tool types."""
        return list(self._handlers.keys())

    def requires_confirmation(self, tool_type: SensitiveToolType) -> bool:
        """
        Check if a tool type requires user confirmation.

        Args:
            tool_type: Tool type to check

        Returns:
            True if confirmation is required
        """
        return tool_type in self._require_confirmation

    async def execute(
        self,
        tool_type: SensitiveToolType,
        params: Dict[str, Any],
        user_confirmation: bool = False,
    ) -> SensitiveToolResult:
        """
        Execute a sensitive tool.

        Args:
            tool_type: Type of tool to execute
            params: Tool parameters
            user_confirmation: Whether user confirmed execution

        Returns:
            SensitiveToolResult with execution result

        Raises:
            ValueError: If tool type is not registered
            PermissionError: If confirmation is required but not provided
        """
        # Check if tool is registered
        if tool_type not in self._handlers:
            return SensitiveToolResult(
                success=False,
                error=f"Sensitive tool type '{tool_type.value}' is not registered",
                requires_local_confirmation=False,
            )

        # Check confirmation requirement
        if self.requires_confirmation(tool_type) and not user_confirmation:
            return SensitiveToolResult(
                success=False,
                error=f"Tool '{tool_type.value}' requires user confirmation",
                requires_local_confirmation=True,
            )

        # Execute the tool
        handler = self._handlers[tool_type]
        try:
            result = await handler(**params)
            return result
        except Exception as e:
            return SensitiveToolResult(
                success=False,
                error=str(e),
                requires_local_confirmation=False,
            )

    async def execute_with_safety_check(
        self,
        tool_type: SensitiveToolType,
        params: Dict[str, Any],
        user_confirmation: bool = False,
    ) -> SensitiveToolResult:
        """
        Execute a sensitive tool with additional safety scanning.

        This method scans string parameters for PII before execution
        to ensure proper handling.

        Args:
            tool_type: Type of tool to execute
            params: Tool parameters
            user_confirmation: Whether user confirmed execution

        Returns:
            SensitiveToolResult with execution result
        """
        # Scan string parameters for PII
        for key, value in params.items():
            if isinstance(value, str):
                scan_result = await self.safety_processor.scan(value)
                if scan_result.risk_level == "high":
                    return SensitiveToolResult(
                        success=False,
                        error=f"Parameter '{key}' contains high-risk sensitive data",
                        requires_local_confirmation=False,
                    )

        # Proceed with normal execution
        return await self.execute(tool_type, params, user_confirmation)


# Built-in sensitive tool handlers

async def _email_send_handler(
    to: str,
    subject: str,
    body: str,
    smtp_host: str,
    smtp_port: int,
    sender_email: str,
    sender_password: str,
    attachments: Optional[List[str]] = None,
) -> SensitiveToolResult:
    """Built-in email sending handler."""
    try:
        import smtplib
        from email.mime.multipart import MIMEMultipart
        from email.mime.text import MIMEText

        msg = MIMEMultipart()
        msg["From"] = sender_email
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        # Add attachments if provided
        if attachments:
            from email.mime.base import MIMEBase
            from email import encoders

            for filepath in attachments:
                try:
                    with open(filepath, "rb") as f:
                        part = MIMEBase("application", "octet-stream")
                        part.set_payload(f.read())
                        encoders.encode_base64(part)
                        part.add_header(
                            "Content-Disposition",
                            f"attachment; filename={filepath.split('/')[-1]}",
                        )
                        msg.attach(part)
                except FileNotFoundError:
                    return SensitiveToolResult(
                        success=False,
                        error=f"Attachment not found: {filepath}",
                    )

        # Send email
        server = smtplib.SMTP(smtp_host, smtp_port)
        server.starttls()
        server.login(sender_email, sender_password)
        server.send_message(msg)
        server.quit()

        return SensitiveToolResult(
            success=True,
            result={"status": "sent", "to": to, "subject": subject},
        )
    except Exception as e:
        return SensitiveToolResult(
            success=False,
            error=f"Failed to send email: {str(e)}",
        )


async def _file_access_handler(
    path: str,
    operation: str = "read",
    content: Optional[str] = None,
) -> SensitiveToolResult:
    """Built-in file access handler."""
    import os

    try:
        # Security check: prevent path traversal
        abs_path = os.path.abspath(path)
        allowed_base = os.environ.get("SAFE_SQUID_ALLOWED_DIR", os.getcwd())
        if not abs_path.startswith(allowed_base):
            return SensitiveToolResult(
                success=False,
                error="Access denied: path outside allowed directory",
            )

        if operation == "read":
            with open(abs_path, "r") as f:
                content = f.read()
            return SensitiveToolResult(success=True, result={"content": content})
        elif operation == "write":
            if content is None:
                return SensitiveToolResult(
                    success=False,
                    error="Content required for write operation",
                )
            with open(abs_path, "w") as f:
                f.write(content)
            return SensitiveToolResult(
                success=True, result={"status": "written", "path": abs_path}
            )
        else:
            return SensitiveToolResult(
                success=False,
                error=f"Unknown operation: {operation}",
            )
    except Exception as e:
        return SensitiveToolResult(
            success=False,
            error=f"File operation failed: {str(e)}",
        )


async def _database_write_handler(
    connection_string: str,
    query: str,
    params: Optional[Dict[str, Any]] = None,
) -> SensitiveToolResult:
    """Built-in database write handler."""
    try:
        # This is a placeholder - actual implementation would use
        # an async database library like asyncpg or aiomysql
        return SensitiveToolResult(
            success=False,
            error="Database write handler not fully implemented. Please provide custom handler.",
        )
    except Exception as e:
        return SensitiveToolResult(
            success=False,
            error=f"Database operation failed: {str(e)}",
        )


def register_builtin_handlers(executor: SensitiveToolExecutor) -> None:
    """
    Register built-in sensitive tool handlers.

    Args:
        executor: SensitiveToolExecutor instance
    """
    executor.register_tool(
        SensitiveToolType.EMAIL_SEND,
        _email_send_handler,
        require_confirmation=True,
    )
    executor.register_tool(
        SensitiveToolType.FILE_ACCESS,
        _file_access_handler,
        require_confirmation=True,
    )
    executor.register_tool(
        SensitiveToolType.DATABASE_WRITE,
        _database_write_handler,
        require_confirmation=True,
    )

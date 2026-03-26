"""
SafeSquid Processor - Local Safety Processor

Handles sensitive information sanitization and placeholder management.
"""

from .sanitizer import Sanitizer
from .mapper import PlaceholderMapper, MapperConfig
from .executor import ToolExecutor
from .audit import AuditLogger
from .context import PlaceholderContext, PlaceholderEntry
from .interceptor import ServiceInterceptor, MCPInterceptor, InterceptorConfig, InterceptorContext
from .restoration import PlaceholderRestorer, RestorationResult, RestorationContext

__all__ = [
    "Sanitizer",
    "PlaceholderMapper",
    "MapperConfig",
    "ToolExecutor",
    "AuditLogger",
    "PlaceholderContext",
    "PlaceholderEntry",
    "ServiceInterceptor",
    "MCPInterceptor",
    "InterceptorConfig",
    "InterceptorContext",
    "PlaceholderRestorer",
    "RestorationResult",
    "RestorationContext",
]

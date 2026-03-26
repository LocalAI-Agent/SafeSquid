"""
SafeSquid Tools - Built-in and Custom Tools

Tools for local execution with sandbox restrictions.
"""

from .builtin import (
    BUILTIN_TOOLS,
    get_builtin_tools,
    register_tool,
    unregister_tool,
    # File operations
    read_file,
    write_file,
    append_file,
    delete_file,
    list_directory,
    create_directory,
    move_file,
    copy_file,
    get_file_info,
    # Search
    search_files,
    search_text,
    # System
    run_command,
    get_environment_variable,
    list_environment_variables,
    get_current_datetime,
    # Utility
    calculator,
    json_parse,
    json_stringify,
    sleep,
    hash_text,
    base64_encode,
    base64_decode,
)

__all__ = [
    "BUILTIN_TOOLS",
    "get_builtin_tools",
    "register_tool",
    "unregister_tool",
    # File operations
    "read_file",
    "write_file",
    "append_file",
    "delete_file",
    "list_directory",
    "create_directory",
    "move_file",
    "copy_file",
    "get_file_info",
    # Search
    "search_files",
    "search_text",
    # System
    "run_command",
    "get_environment_variable",
    "list_environment_variables",
    "get_current_datetime",
    # Utility
    "calculator",
    "json_parse",
    "json_stringify",
    "sleep",
    "hash_text",
    "base64_encode",
    "base64_decode",
]

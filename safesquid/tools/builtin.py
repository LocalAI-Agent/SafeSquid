"""
Built-in Tools

SafeSquid built-in tools for local execution.
"""

import os
import json
import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Callable
from datetime import datetime


logger = logging.getLogger(__name__)


# ============================================================================
# File System Tools
# ============================================================================

async def read_file(path: str, encoding: str = "utf-8") -> str:
    """Read contents of a file."""
    file_path = Path(path).expanduser()
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    with open(file_path, 'r', encoding=encoding) as f:
        return f.read()


async def write_file(path: str, content: str, encoding: str = "utf-8") -> bool:
    """Write content to a file."""
    file_path = Path(path).expanduser()
    file_path.parent.mkdir(parents=True, exist_ok=True)

    with open(file_path, 'w', encoding=encoding) as f:
        f.write(content)

    return True


async def append_file(path: str, content: str, encoding: str = "utf-8") -> bool:
    """Append content to a file."""
    file_path = Path(path).expanduser()

    with open(file_path, 'a', encoding=encoding) as f:
        f.write(content)

    return True


async def delete_file(path: str) -> bool:
    """Delete a file."""
    file_path = Path(path).expanduser()
    if file_path.exists():
        file_path.unlink()
        return True
    return False


async def list_directory(path: str = ".", pattern: Optional[str] = None) -> List[str]:
    """List contents of a directory."""
    dir_path = Path(path).expanduser()
    if not dir_path.exists():
        raise FileNotFoundError(f"Directory not found: {path}")

    if not dir_path.is_dir():
        raise NotADirectoryError(f"Not a directory: {path}")

    if pattern:
        import fnmatch
        return [
            str(p.name) for p in dir_path.iterdir()
            if fnmatch.fnmatch(p.name, pattern)
        ]

    return [str(p.name) for p in dir_path.iterdir()]


async def create_directory(path: str, parents: bool = True) -> bool:
    """Create a directory."""
    dir_path = Path(path).expanduser()

    if parents:
        dir_path.mkdir(parents=True, exist_ok=True)
    else:
        dir_path.mkdir(exist_ok=True)

    return True


async def move_file(src: str, dst: str) -> bool:
    """Move or rename a file."""
    src_path = Path(src).expanduser()
    dst_path = Path(dst).expanduser()

    if not src_path.exists():
        raise FileNotFoundError(f"Source not found: {src}")

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    src_path.rename(dst_path)
    return True


async def copy_file(src: str, dst: str) -> bool:
    """Copy a file."""
    import shutil

    src_path = Path(src).expanduser()
    dst_path = Path(dst).expanduser()

    if not src_path.exists():
        raise FileNotFoundError(f"Source not found: {src}")

    shutil.copy2(src_path, dst_path)
    return True


async def get_file_info(path: str) -> Dict[str, Any]:
    """Get file metadata."""
    file_path = Path(path).expanduser()

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    stat = file_path.stat()

    return {
        "name": file_path.name,
        "path": str(file_path.absolute()),
        "size": stat.st_size,
        "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
        "modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
        "is_file": file_path.is_file(),
        "is_directory": file_path.is_dir(),
    }


# ============================================================================
# Search Tools
# ============================================================================

async def search_files(
    path: str = ".",
    pattern: str = "*",
    recursive: bool = True,
) -> List[str]:
    """Search for files matching a pattern."""
    import fnmatch

    search_path = Path(path).expanduser()
    results = []

    if recursive:
        for root, dirs, files in os.walk(search_path):
            for filename in files:
                if fnmatch.fnmatch(filename, pattern):
                    results.append(str(Path(root) / filename))
    else:
        for file in search_path.iterdir():
            if file.is_file() and fnmatch.fnmatch(file.name, pattern):
                results.append(str(file))

    return results


async def search_text(
    path: str,
    query: str,
    case_sensitive: bool = False,
    include_pattern: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Search for text within files."""
    search_path = Path(path).expanduser()
    results = []

    flags = 0 if case_sensitive else re.IGNORECASE

    try:
        import re
        pattern = re.compile(re.escape(query), flags)
    except Exception as e:
        logger.error(f"Invalid search pattern: {e}")
        return []

    for file in search_path.rglob("*"):
        if not file.is_file():
            continue

        if include_pattern:
            import fnmatch
            if not fnmatch.fnmatch(file.name, include_pattern):
                continue

        try:
            with open(file, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()
                matches = pattern.findall(content)
                if matches:
                    results.append({
                        "file": str(file),
                        "matches": len(matches),
                    })
        except Exception:
            continue

    return results


# ============================================================================
# System Tools
# ============================================================================

async def run_command(
    command: str,
    shell: bool = True,
    timeout: float = 30.0,
    cwd: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Run a shell command.

    WARNING: Use with caution. Only run trusted commands.
    """
    try:
        process = await asyncio.create_subprocess_shell(
            command if shell else command[0],
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
        )

        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=timeout,
        )

        return {
            "returncode": process.returncode,
            "stdout": stdout.decode('utf-8', errors='ignore'),
            "stderr": stderr.decode('utf-8', errors='ignore'),
            "success": process.returncode == 0,
        }

    except asyncio.TimeoutError:
        process.kill()
        return {
            "returncode": -1,
            "stdout": "",
            "stderr": f"Command timed out after {timeout}s",
            "success": False,
        }


async def get_environment_variable(name: str) -> Optional[str]:
    """Get an environment variable."""
    return os.environ.get(name)


async def list_environment_variables() -> Dict[str, str]:
    """List all environment variables."""
    return dict(os.environ)


async def get_current_datetime() -> Dict[str, str]:
    """Get current date and time."""
    now = datetime.now()

    return {
        "iso": now.isoformat(),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "timezone": datetime.now().astimezone().tzname(),
    }


# ============================================================================
# Utility Tools
# ============================================================================

async def calculator(expression: str) -> float:
    """
    Evaluate a mathematical expression.

    Uses safe eval with restricted globals.
    """
    allowed_names = {"__builtins__": {}}

    try:
        # Only allow basic math operations
        result = eval(expression, allowed_names, {})
        return float(result)
    except Exception as e:
        raise ValueError(f"Invalid expression: {e}")


async def json_parse(text: str) -> Any:
    """Parse JSON text."""
    return json.loads(text)


async def json_stringify(data: Any, indent: int = 2) -> str:
    """Convert data to JSON string."""
    return json.dumps(data, indent=indent, default=str)


async def sleep(seconds: float) -> bool:
    """Sleep for a specified duration."""
    await asyncio.sleep(seconds)
    return True


async def hash_text(text: str, algorithm: str = "md5") -> str:
    """Hash text using specified algorithm."""
    import hashlib

    algorithms = {
        "md5": hashlib.md5,
        "sha1": hashlib.sha1,
        "sha256": hashlib.sha256,
        "sha512": hashlib.sha512,
    }

    if algorithm not in algorithms:
        raise ValueError(f"Unknown algorithm: {algorithm}")

    return algorithms[algorithm](text.encode()).hexdigest()


async def base64_encode(text: str) -> str:
    """Base64 encode text."""
    import base64
    return base64.b64encode(text.encode()).decode()


async def base64_decode(text: str) -> str:
    """Base64 decode text."""
    import base64
    return base64.b64decode(text.encode()).decode()


# ============================================================================
# Tool Registry
# ============================================================================

BUILTIN_TOOLS: Dict[str, Callable] = {
    # File operations
    "read_file": read_file,
    "write_file": write_file,
    "append_file": append_file,
    "delete_file": delete_file,
    "list_directory": list_directory,
    "create_directory": create_directory,
    "move_file": move_file,
    "copy_file": copy_file,
    "get_file_info": get_file_info,

    # Search
    "search_files": search_files,
    "search_text": search_text,

    # System
    "run_command": run_command,
    "get_environment_variable": get_environment_variable,
    "list_environment_variables": list_environment_variables,
    "get_current_datetime": get_current_datetime,

    # Utility
    "calculator": calculator,
    "json_parse": json_parse,
    "json_stringify": json_stringify,
    "sleep": sleep,
    "hash_text": hash_text,
    "base64_encode": base64_encode,
    "base64_decode": base64_decode,
}


def get_builtin_tools() -> Dict[str, Callable]:
    """Get all built-in tools."""
    return BUILTIN_TOOLS.copy()


def register_tool(name: str, func: Callable) -> None:
    """Register a custom tool."""
    BUILTIN_TOOLS[name] = func
    logger.info(f"Registered custom tool: {name}")


def unregister_tool(name: str) -> bool:
    """Unregister a tool."""
    if name in BUILTIN_TOOLS:
        del BUILTIN_TOOLS[name]
        return True
    return False

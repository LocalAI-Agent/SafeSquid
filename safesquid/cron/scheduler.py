"""
Cron - Scheduled Task System

Schedules and runs periodic tasks.
"""

import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import re
import uuid


logger = logging.getLogger(__name__)


@dataclass
class ScheduledTask:
    """Represents a scheduled task."""
    name: str
    interval_seconds: int
    handler: Callable
    last_run: Optional[datetime] = None
    next_run: datetime = field(default_factory=datetime.utcnow)
    enabled: bool = True
    run_count: int = 0
    task_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    max_retries: int = 3
    retry_count: int = 0


class CronParser:
    """
    Simple cron expression parser.

    Supports: * * * * *
              | | | | |
              | | | | +---- Day of week (0-6, Sunday=0)
              | | | +------ Month (1-12)
              | | +-------- Day of month (1-31)
              | +---------- Hour (0-23)
              +------------ Minute (0-59)

    Special expressions:
    - @every 5m  - Run every 5 minutes
    - @hourly    - Run every hour
    - @daily     - Run every day at midnight
    - @weekly    - Run every week on Sunday at midnight
    """

    SPECIAL_EXPRESSIONS = {
        "@hourly": "0 * * * *",
        "@daily": "0 0 * * *",
        "@weekly": "0 0 * * 0",
        "@monthly": "0 0 1 * *",
        "@yearly": "0 0 1 1 *",
    }

    @classmethod
    def parse(cls, expression: str) -> Optional[int]:
        """
        Parse a cron expression and return interval in seconds.

        This is a simplified implementation that returns the minimum
        interval for the expression.

        Args:
            expression: Cron expression

        Returns:
            Interval in seconds, or None if invalid
        """
        # Handle special expressions
        if expression.startswith("@"):
            if expression in cls.SPECIAL_EXPRESSIONS:
                expression = cls.SPECIAL_EXPRESSIONS[expression]
            elif expression.startswith("@every "):
                return cls._parse_duration(expression[7:])
            else:
                return None

        parts = expression.split()
        if len(parts) != 5:
            return None

        minute, hour, day, month, weekday = parts

        # Calculate minimum interval based on wildcards
        interval = 60  # Default: every hour

        if minute == "*":
            interval = 60  # Every hour
        elif "," in minute:
            interval = 60 // len(minute.split(","))
        elif "/" in minute:
            interval = int(minute.split("/")[1]) * 60
        else:
            interval = 60  # Specific minute, hourly

        if hour != "*":
            interval *= 24  # Daily

        if day != "*":
            interval *= 30  # Monthly

        if month != "*":
            interval *= 12  # Yearly

        return interval

    @classmethod
    def _parse_duration(cls, duration: str) -> Optional[int]:
        """Parse a duration string like '5m', '1h', '30s'."""
        match = re.match(r"^(\d+)(s|m|h|d)$", duration)
        if not match:
            return None

        value = int(match.group(1))
        unit = match.group(2)

        if unit == "s":
            return value
        elif unit == "m":
            return value * 60
        elif unit == "h":
            return value * 3600
        elif unit == "d":
            return value * 86400

        return None


class CronScheduler:
    """
    Scheduler for periodic tasks.

    Features:
    - Cron expression support
    - Duration-based intervals
    - Task enable/disable
    - Retry on failure
    - Graceful shutdown
    """

    def __init__(self):
        self._tasks: Dict[str, ScheduledTask] = {}
        self._running = False
        self._task_handles: Dict[str, asyncio.Task] = {}

    def add(
        self,
        name: str,
        interval: int,
        handler: Callable,
        enabled: bool = True,
        max_retries: int = 3,
    ) -> str:
        """
        Add a scheduled task.

        Args:
            name: Task name
            interval: Interval in seconds
            handler: Async or sync handler function
            enabled: Whether task is enabled
            max_retries: Maximum retry attempts on failure

        Returns:
            Task ID
        """
        task = ScheduledTask(
            name=name,
            interval_seconds=interval,
            handler=handler,
            enabled=enabled,
            max_retries=max_retries,
            next_run=datetime.utcnow() + timedelta(seconds=interval),
        )

        self._tasks[name] = task
        logger.info(f"Added scheduled task '{name}' (interval: {interval}s)")

        return task.task_id

    def add_cron(
        self,
        name: str,
        cron_expression: str,
        handler: Callable,
        enabled: bool = True,
    ) -> Optional[str]:
        """
        Add a task using cron expression.

        Args:
            name: Task name
            cron_expression: Cron expression
            handler: Handler function
            enabled: Whether task is enabled

        Returns:
            Task ID or None if invalid expression
        """
        interval = CronParser.parse(cron_expression)
        if interval is None:
            logger.error(f"Invalid cron expression: {cron_expression}")
            return None

        return self.add(name, interval, handler, enabled)

    def remove(self, name: str) -> bool:
        """
        Remove a scheduled task.

        Args:
            name: Task name

        Returns:
            True if removed, False if not found
        """
        if name not in self._tasks:
            return False

        # Cancel running task
        if name in self._task_handles:
            self._task_handles[name].cancel()
            del self._task_handles[name]

        del self._tasks[name]
        logger.info(f"Removed scheduled task '{name}'")
        return True

    def enable(self, name: str) -> bool:
        """Enable a task."""
        if name not in self._tasks:
            return False
        self._tasks[name].enabled = True
        return True

    def disable(self, name: str) -> bool:
        """Disable a task."""
        if name not in self._tasks:
            return False
        self._tasks[name].enabled = False
        return True

    def get_task(self, name: str) -> Optional[ScheduledTask]:
        """Get task info by name."""
        return self._tasks.get(name)

    def list_tasks(self) -> List[Dict[str, Any]]:
        """List all scheduled tasks."""
        return [
            {
                "name": task.name,
                "interval_seconds": task.interval_seconds,
                "enabled": task.enabled,
                "last_run": task.last_run.isoformat() if task.last_run else None,
                "next_run": task.next_run.isoformat(),
                "run_count": task.run_count,
            }
            for task in self._tasks.values()
        ]

    async def start(self) -> None:
        """Start the scheduler."""
        if self._running:
            return

        self._running = True
        logger.info("Cron scheduler started")

        # Create task handles for all enabled tasks
        for name, task in self._tasks.items():
            if task.enabled:
                self._task_handles[name] = asyncio.create_task(
                    self._run_task_loop(task),
                    name=f"cron-{name}",
                )

    async def stop(self) -> None:
        """Stop the scheduler gracefully."""
        self._running = False

        # Cancel all task handles
        for handle in self._task_handles.values():
            handle.cancel()

        # Wait for all tasks to complete
        if self._task_handles:
            await asyncio.gather(*self._task_handles.values(), return_exceptions=True)

        self._task_handles.clear()
        logger.info("Cron scheduler stopped")

    async def _run_task_loop(self, task: ScheduledTask) -> None:
        """Run a task periodically."""
        while self._running and task.enabled:
            # Wait until next run time
            now = datetime.utcnow()
            if task.next_run > now:
                delay = (task.next_run - now).total_seconds()
                await asyncio.sleep(delay)

            # Run the task
            if task.enabled:
                await self._execute_task(task)

        logger.debug(f"Task loop ended for {task.name}")

    async def _execute_task(self, task: ScheduledTask) -> None:
        """Execute a task with error handling and retries."""
        task.last_run = datetime.utcnow()
        task.next_run = datetime.utcnow() + timedelta(seconds=task.interval_seconds)

        try:
            logger.debug(f"Running task '{task.name}'")

            result = task.handler()
            if asyncio.iscoroutine(result):
                await result

            task.run_count += 1
            task.retry_count = 0  # Reset retry count on success

        except asyncio.CancelledError:
            raise
        except Exception as e:
            task.retry_count += 1
            logger.error(f"Task '{task.name}' failed (attempt {task.retry_count}/{task.max_retries}): {e}")

            if task.retry_count >= task.max_retries:
                logger.error(f"Task '{task.name}' disabled after {task.max_retries} failures")
                task.enabled = False

    async def run_once(self, name: str) -> bool:
        """
        Run a task immediately (once).

        Args:
            name: Task name

        Returns:
            True if executed, False if not found
        """
        if name not in self._tasks:
            return False

        task = self._tasks[name]
        await self._execute_task(task)
        return True


# Global scheduler instance
_default_scheduler: Optional[CronScheduler] = None


def get_scheduler() -> CronScheduler:
    """Get the default scheduler."""
    global _default_scheduler
    if _default_scheduler is None:
        _default_scheduler = CronScheduler()
    return _default_scheduler


def schedule(
    name: str,
    interval: int,
    handler: Callable,
    enabled: bool = True,
) -> str:
    """Add a task to the default scheduler."""
    return get_scheduler().add(name, interval, handler, enabled)


def schedule_cron(
    name: str,
    cron_expression: str,
    handler: Callable,
    enabled: bool = True,
) -> Optional[str]:
    """Add a cron task to the default scheduler."""
    return get_scheduler().add_cron(name, cron_expression, handler, enabled)

"""
Heartbeat - Active Wake-up System

Provides periodic wake-up signals for the agent to perform background tasks.
"""

import asyncio
import logging
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass, field
import uuid
import time


logger = logging.getLogger(__name__)


@dataclass
class HeartbeatConfig:
    """Configuration for heartbeat system."""
    interval_seconds: int = 60
    max_listeners: int = 100
    timeout_seconds: float = 30.0


@dataclass
class HeartbeatEvent:
    """Represents a heartbeat event."""
    timestamp: float = field(default_factory=time.time)
    sequence: int = 0
    event_id: str = field(default_factory=lambda: str(uuid.uuid4()))


class HeartbeatManager:
    """
    Manages periodic heartbeat signals for background task execution.

    Features:
    - Configurable heartbeat interval
    - Multiple listener support
    - Async event dispatch
    - Graceful start/stop
    """

    def __init__(self, config: Optional[HeartbeatConfig] = None):
        """
        Initialize the heartbeat manager.

        Args:
            config: Heartbeat configuration
        """
        self.config = config or HeartbeatConfig()
        self._listeners: Dict[str, Callable] = {}
        self._running = False
        self._sequence = 0
        self._task: Optional[asyncio.Task] = None

    def register(
        self,
        handler: Callable[[HeartbeatEvent], Any],
        listener_id: Optional[str] = None,
    ) -> str:
        """
        Register a heartbeat listener.

        Args:
            handler: Async or sync handler function
            listener_id: Optional listener identifier

        Returns:
            Listener ID
        """
        if listener_id is None:
            listener_id = str(uuid.uuid4())

        if len(self._listeners) >= self.config.max_listeners:
            logger.warning("Maximum listeners reached")
            return listener_id

        self._listeners[listener_id] = handler
        logger.debug(f"Registered heartbeat listener: {listener_id}")

        return listener_id

    def unregister(self, listener_id: str) -> bool:
        """
        Unregister a listener.

        Args:
            listener_id: Listener ID to remove

        Returns:
            True if removed, False if not found
        """
        if listener_id in self._listeners:
            del self._listeners[listener_id]
            logger.debug(f"Unregistered heartbeat listener: {listener_id}")
            return True
        return False

    async def start(self) -> None:
        """Start the heartbeat loop."""
        if self._running:
            return

        self._running = True
        self._task = asyncio.create_task(self._heartbeat_loop(), name="heartbeat")
        logger.info(f"Heartbeat started (interval: {self.config.interval_seconds}s)")

    async def stop(self) -> None:
        """Stop the heartbeat loop gracefully."""
        self._running = False

        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

        self._task = None
        logger.info("Heartbeat stopped")

    async def trigger(self) -> HeartbeatEvent:
        """
        Manually trigger a heartbeat.

        Returns:
            The triggered heartbeat event
        """
        event = self._create_event()
        await self._dispatch_event(event)
        return event

    def _create_event(self) -> HeartbeatEvent:
        """Create a new heartbeat event."""
        self._sequence += 1
        return HeartbeatEvent(
            timestamp=time.time(),
            sequence=self._sequence,
        )

    async def _heartbeat_loop(self) -> None:
        """Main heartbeat loop."""
        while self._running:
            try:
                event = self._create_event()
                await self._dispatch_event(event)

                # Wait for next interval
                await asyncio.sleep(self.config.interval_seconds)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Heartbeat error: {e}")
                # Continue despite errors
                await asyncio.sleep(self.config.interval_seconds)

    async def _dispatch_event(self, event: HeartbeatEvent) -> None:
        """Dispatch event to all listeners."""
        if not self._listeners:
            return

        logger.debug(f"Dispatching heartbeat #{event.sequence}")

        # Dispatch to all listeners concurrently
        tasks = []
        for listener_id, handler in self._listeners.items():
            task = self._call_listener(listener_id, handler, event)
            tasks.append(task)

        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Log any errors
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    listener_id = list(self._listeners.keys())[i]
                    logger.error(f"Listener {listener_id} error: {result}")

    async def _call_listener(
        self,
        listener_id: str,
        handler: Callable,
        event: HeartbeatEvent,
    ) -> Any:
        """Call a listener with timeout."""
        try:
            result = handler(event)
            if asyncio.iscoroutine(result):
                return await asyncio.wait_for(result, timeout=self.config.timeout_seconds)
            return result
        except asyncio.TimeoutError:
            logger.warning(f"Listener {listener_id} timed out")
            raise
        except Exception as e:
            logger.error(f"Listener {listener_id} failed: {e}")
            raise

    def get_stats(self) -> Dict[str, Any]:
        """Get heartbeat statistics."""
        return {
            "running": self._running,
            "sequence": self._sequence,
            "listeners": len(self._listeners),
            "interval_seconds": self.config.interval_seconds,
        }


class WakeupScheduler:
    """
    Schedules one-time or periodic wake-up events.

    More flexible than HeartbeatManager for complex scheduling needs.
    """

    def __init__(self):
        self._scheduled: Dict[str, asyncio.Task] = {}
        self._callbacks: Dict[str, Callable] = {}

    def schedule_once(
        self,
        delay_seconds: float,
        callback: Callable[[], Any],
        callback_id: Optional[str] = None,
    ) -> str:
        """
        Schedule a one-time wake-up.

        Args:
            delay_seconds: Delay before wake-up
            callback: Function to call
            callback_id: Optional identifier

        Returns:
            Schedule ID
        """
        if callback_id is None:
            callback_id = str(uuid.uuid4())

        async def wrapper():
            await asyncio.sleep(delay_seconds)
            try:
                result = callback()
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                logger.error(f"Wakeup callback error: {e}")
            finally:
                self._scheduled.pop(callback_id, None)
                self._callbacks.pop(callback_id, None)

        task = asyncio.create_task(wrapper(), name=f"wakeup-{callback_id}")
        self._scheduled[callback_id] = task
        self._callbacks[callback_id] = callback

        logger.debug(f"Scheduled one-time wake-up: {callback_id} in {delay_seconds}s")
        return callback_id

    def schedule_periodic(
        self,
        interval_seconds: float,
        callback: Callable[[], Any],
        callback_id: Optional[str] = None,
    ) -> str:
        """
        Schedule a periodic wake-up.

        Args:
            interval_seconds: Interval between wake-ups
            callback: Function to call
            callback_id: Optional identifier

        Returns:
            Schedule ID
        """
        if callback_id is None:
            callback_id = f"periodic_{uuid.uuid4().hex[:8]}"

        async def wrapper():
            while callback_id in self._scheduled:
                try:
                    result = callback()
                    if asyncio.iscoroutine(result):
                        await result
                except Exception as e:
                    logger.error(f"Periodic callback error: {e}")

                await asyncio.sleep(interval_seconds)

        task = asyncio.create_task(wrapper(), name=f"wakeup-periodic-{callback_id}")
        self._scheduled[callback_id] = task
        self._callbacks[callback_id] = callback

        logger.debug(f"Scheduled periodic wake-up: {callback_id} every {interval_seconds}s")
        return callback_id

    def cancel(self, callback_id: str) -> bool:
        """
        Cancel a scheduled wake-up.

        Args:
            callback_id: Schedule ID to cancel

        Returns:
            True if cancelled, False if not found
        """
        if callback_id not in self._scheduled:
            return False

        task = self._scheduled[callback_id]
        task.cancel()

        self._scheduled.pop(callback_id, None)
        self._callbacks.pop(callback_id, None)

        logger.debug(f"Cancelled wake-up: {callback_id}")
        return True

    def cancel_all(self) -> None:
        """Cancel all scheduled wake-ups."""
        for callback_id in list(self._scheduled.keys()):
            self.cancel(callback_id)
        logger.info("Cancelled all scheduled wake-ups")


# Global instances
_heartbeat: Optional[HeartbeatManager] = None
_wakeup: Optional[WakeupScheduler] = None


def get_heartbeat() -> HeartbeatManager:
    """Get the global heartbeat manager."""
    global _heartbeat
    if _heartbeat is None:
        _heartbeat = HeartbeatManager()
    return _heartbeat


def get_wakeup_scheduler() -> WakeupScheduler:
    """Get the global wakeup scheduler."""
    global _wakeup
    if _wakeup is None:
        _wakeup = WakeupScheduler()
    return _wakeup

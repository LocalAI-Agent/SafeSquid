"""
A2A (Agent-to-Agent) Protocol Client.

Provides client functionality for agent-to-agent communication
using JSON-RPC 2.0 over HTTP with SSE streaming support.
"""

import json
import uuid
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
from pydantic import BaseModel

from agent_framework.a2a.types import (
    A2AError,
    A2ARequest,
    A2AResponse,
    AgentCapability,
    DiscoveryResponse,
    TaskStatus,
    TaskState,
)


class A2AClient:
    """
    A2A protocol client for agent communication.

    Enables delegation of tasks to remote agents and discovery
    of agent capabilities.
    """

    def __init__(
        self,
        base_url: str,
        timeout: int = 30,
        api_key: Optional[str] = None,
    ):
        """
        Initialize A2A client.

        Args:
            base_url: Remote agent base URL
            timeout: Request timeout in seconds
            api_key: Optional API key for authentication
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.api_key = api_key
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"

            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=self.timeout,
                headers=headers,
            )
        return self._client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def discover_capabilities(self) -> List[AgentCapability]:
        """
        Discover remote agent capabilities.

        Returns:
            List of available capabilities
        """
        client = await self._get_client()
        response = await client.get("/capabilities")
        response.raise_for_status()

        data = response.json()
        capabilities_data = data.get("capabilities", [])

        return [
            AgentCapability(
                name=c.get("name", ""),
                description=c.get("description", ""),
                input_schema=c.get("input_schema", {}),
                output_schema=c.get("output_schema", {}),
            )
            for c in capabilities_data
        ]

    async def get_discovery(self) -> DiscoveryResponse:
        """
        Get full agent discovery information.

        Returns:
            DiscoveryResponse with agent info
        """
        client = await self._get_client()
        response = await client.get("/.well-known/a2a")
        response.raise_for_status()

        data = response.json()
        return DiscoveryResponse(
            agent_id=data.get("agent_id", ""),
            agent_name=data.get("agent_name", ""),
            capabilities=[
                AgentCapability(**c) for c in data.get("capabilities", [])
            ],
            protocol_version=data.get("protocol_version", "1.0"),
            endpoints=data.get("endpoints", {}),
        )

    async def delegate_task(
        self,
        task: str,
        params: Dict[str, Any],
        stream: bool = False,
        request_id: Optional[str] = None,
    ) -> A2AResponse:
        """
        Delegate task to remote agent.

        Args:
            task: Task name (capability name)
            params: Task parameters
            stream: Whether to use SSE streaming
            request_id: Optional request ID

        Returns:
            A2AResponse with result
        """
        request = A2ARequest.create(
            method="execute",
            params={"task": task, "params": params},
            request_id=request_id,
        )

        if stream:
            # For streaming, we return immediately with task ID
            # and client can poll for results
            raise NotImplementedError(
                "Streaming delegation not yet implemented. Use poll_task() instead."
            )

        return await self.send_request(request)

    async def send_request(self, request: A2ARequest) -> A2AResponse:
        """
        Send JSON-RPC request.

        Args:
            request: A2ARequest to send

        Returns:
            A2AResponse from server
        """
        client = await self._get_client()

        try:
            response = await client.post(
                "/rpc",
                json=request.model_dump(),
            )
            response.raise_for_status()

            data = response.json()
            return A2AResponse(
                id=data.get("id", request.id),
                result=data.get("result"),
                error=data.get("error"),
            )
        except httpx.HTTPStatusError as e:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INTERNAL_ERROR,
                message=f"HTTP error: {e.response.status_code}",
            )
        except httpx.RequestError as e:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.AGENT_UNAVAILABLE,
                message=f"Request failed: {str(e)}",
            )
        except Exception as e:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INTERNAL_ERROR,
                message=f"Unexpected error: {str(e)}",
            )

    async def execute_method(
        self,
        method: str,
        params: Dict[str, Any],
    ) -> A2AResponse:
        """
        Execute a specific method on remote agent.

        Args:
            method: Method name
            params: Method parameters

        Returns:
            A2AResponse with result
        """
        request = A2ARequest.create(method=method, params=params)
        return await self.send_request(request)

    async def poll_task(
        self,
        task_id: str,
        interval: float = 1.0,
        max_wait: float = 300.0,
    ) -> TaskState:
        """
        Poll for task completion.

        Args:
            task_id: Task ID to poll
            interval: Polling interval in seconds
            max_wait: Maximum wait time in seconds

        Returns:
            TaskState with final result

        Raises:
            TimeoutError: If task doesn't complete within max_wait
        """
        import asyncio
        import time

        start_time = time.time()

        while True:
            response = await self.execute_method(
                "get_task_status",
                {"task_id": task_id},
            )

            if response.error:
                raise Exception(f"Task polling failed: {response.error}")

            task_state = TaskState(**response.result)

            if task_state.status in (
                TaskStatus.COMPLETED,
                TaskStatus.FAILED,
                TaskStatus.CANCELLED,
            ):
                return task_state

            if time.time() - start_time > max_wait:
                raise TimeoutError(
                    f"Task {task_id} did not complete within {max_wait}s"
                )

            await asyncio.sleep(interval)

    async def stream_task(
        self,
        task_id: str,
    ) -> AsyncIterator[Dict[str, Any]]:
        """
        Stream task updates via SSE.

        Args:
            task_id: Task ID to stream

        Yields:
            Task update events
        """
        client = await self._get_client()

        async with client.stream(
            "GET",
            f"/tasks/{task_id}/stream",
        ) as response:
            response.raise_for_status()

            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]  # Remove "data: " prefix
                    if data == "[DONE]":
                        break
                    try:
                        yield json.loads(data)
                    except json.JSONDecodeError:
                        continue

    async def cancel_task(self, task_id: str) -> A2AResponse:
        """
        Cancel a running task.

        Args:
            task_id: Task ID to cancel

        Returns:
            A2AResponse with cancellation result
        """
        return await self.execute_method(
            "cancel_task",
            {"task_id": task_id},
        )

    async def health_check(self) -> bool:
        """
        Check if remote agent is healthy.

        Returns:
            True if agent is healthy
        """
        client = await self._get_client()
        try:
            response = await client.get("/health")
            return response.status_code == 200
        except Exception:
            return False

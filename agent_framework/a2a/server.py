"""
A2A (Agent-to-Agent) Protocol Server.

Provides server functionality for receiving delegated tasks
from other agents using JSON-RPC 2.0 over HTTP.
"""

import asyncio
import json
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from pydantic import BaseModel

from agent_framework.a2a.types import (
    A2AError,
    A2ARequest,
    A2AResponse,
    AgentCapability,
    DiscoveryResponse,
    TaskState,
    TaskStatus,
)


class A2AServer:
    """
    A2A protocol server for receiving delegated tasks.

    Exposes agent capabilities via HTTP and handles JSON-RPC requests
    from other agents.
    """

    def __init__(
        self,
        agent_id: str,
        agent_name: str,
        host: str = "0.0.0.0",
        port: int = 8080,
    ):
        """
        Initialize A2A server.

        Args:
            agent_id: Unique agent identifier
            agent_name: Human-readable agent name
            host: Server host
            port: Server port
        """
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.host = host
        self.port = port
        self._capabilities: Dict[str, AgentCapability] = {}
        self._handlers: Dict[str, Callable] = {}
        self._tasks: Dict[str, TaskState] = {}
        self._server = None
        self._running = False

    def register_capability(
        self,
        capability: AgentCapability,
        handler: Callable,
    ) -> None:
        """
        Register a capability with its handler.

        Args:
            capability: Capability definition
            handler: Async handler function
        """
        self._capabilities[capability.name] = capability
        self._handlers[capability.name] = handler

    def unregister_capability(self, name: str) -> None:
        """
        Unregister a capability.

        Args:
            name: Capability name
        """
        if name in self._capabilities:
            del self._capabilities[name]
        if name in self._handlers:
            del self._handlers[name]

    def get_capabilities(self) -> List[AgentCapability]:
        """Get all registered capabilities."""
        return list(self._capabilities.values())

    async def handle_request(self, request: A2ARequest) -> A2AResponse:
        """
        Handle incoming JSON-RPC request.

        Args:
            request: A2ARequest to handle

        Returns:
            A2AResponse
        """
        method = request.method
        params = request.params

        try:
            if method == "execute":
                return await self._handle_execute(request, params)
            elif method == "get_task_status":
                return await self._handle_get_task_status(request, params)
            elif method == "cancel_task":
                return await self._handle_cancel_task(request, params)
            elif method == "discover":
                return await self._handle_discover(request, params)
            else:
                return A2AResponse.error(
                    request_id=request.id,
                    code=A2AError.METHOD_NOT_FOUND,
                    message=f"Method not found: {method}",
                )
        except Exception as e:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INTERNAL_ERROR,
                message=f"Internal error: {str(e)}",
            )

    async def _handle_execute(
        self,
        request: A2ARequest,
        params: Dict[str, Any],
    ) -> A2AResponse:
        """Handle execute method."""
        task_name = params.get("task")
        task_params = params.get("params", {})

        if not task_name:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INVALID_PARAMS,
                message="Missing 'task' parameter",
            )

        if task_name not in self._handlers:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.CAPABILITY_NOT_FOUND,
                message=f"Capability not found: {task_name}",
            )

        # Create task state
        task_id = str(uuid.uuid4())
        task_state = TaskState(
            id=task_id,
            status=TaskStatus.RUNNING,
            method=task_name,
            params=task_params,
            agent_url=f"http://{self.host}:{self.port}",
        )
        self._tasks[task_id] = task_state

        # Execute handler in background
        handler = self._handlers[task_name]
        asyncio.create_task(self._execute_task(task_id, handler, task_params))

        # Return task ID immediately
        return A2AResponse.success(
            request_id=request.id,
            result={"task_id": task_id, "status": TaskStatus.RUNNING},
        )

    async def _execute_task(
        self,
        task_id: str,
        handler: Callable,
        params: Dict[str, Any],
    ) -> None:
        """Execute task in background."""
        try:
            result = await handler(**params)
            self._tasks[task_id].status = TaskStatus.COMPLETED
            self._tasks[task_id].result = result
        except Exception as e:
            self._tasks[task_id].status = TaskStatus.FAILED
            self._tasks[task_id].error = str(e)
        finally:
            self._tasks[task_id].updated_at = datetime.utcnow()

    async def _handle_get_task_status(
        self,
        request: A2ARequest,
        params: Dict[str, Any],
    ) -> A2AResponse:
        """Handle get_task_status method."""
        task_id = params.get("task_id")

        if not task_id:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INVALID_PARAMS,
                message="Missing 'task_id' parameter",
            )

        if task_id not in self._tasks:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INVALID_PARAMS,
                message=f"Task not found: {task_id}",
            )

        return A2AResponse.success(
            request_id=request.id,
            result=self._tasks[task_id].to_dict(),
        )

    async def _handle_cancel_task(
        self,
        request: A2ARequest,
        params: Dict[str, Any],
    ) -> A2AResponse:
        """Handle cancel_task method."""
        task_id = params.get("task_id")

        if not task_id:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INVALID_PARAMS,
                message="Missing 'task_id' parameter",
            )

        if task_id not in self._tasks:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INVALID_PARAMS,
                message=f"Task not found: {task_id}",
            )

        task = self._tasks[task_id]
        if task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED):
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INVALID_PARAMS,
                message=f"Cannot cancel task in status: {task.status}",
            )

        task.status = TaskStatus.CANCELLED
        task.updated_at = datetime.utcnow()

        return A2AResponse.success(
            request_id=request.id,
            result={"task_id": task_id, "status": TaskStatus.CANCELLED},
        )

    async def _handle_discover(
        self,
        request: A2ARequest,
        params: Dict[str, Any],
    ) -> A2AResponse:
        """Handle discover method."""
        discovery = DiscoveryResponse(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            capabilities=self.get_capabilities(),
            protocol_version="1.0",
            endpoints={
                "rpc": f"http://{self.host}:{self.port}/rpc",
                "health": f"http://{self.host}:{self.port}/health",
                "capabilities": f"http://{self.host}:{self.port}/capabilities",
            },
        )

        return A2AResponse.success(
            request_id=request.id,
            result=discovery.to_dict(),
        )

    def get_discovery_response(self) -> DiscoveryResponse:
        """Get discovery response for well-known endpoint."""
        return DiscoveryResponse(
            agent_id=self.agent_id,
            agent_name=self.agent_name,
            capabilities=self.get_capabilities(),
            protocol_version="1.0",
            endpoints={
                "rpc": f"http://{self.host}:{self.port}/rpc",
                "health": f"http://{self.host}:{self.port}/health",
                "capabilities": f"http://{self.host}:{self.port}/capabilities",
            },
        )

    async def run(self) -> None:
        """Start A2A server."""
        try:
            from aiohttp import web
        except ImportError:
            raise ImportError(
                "aiohttp package is required for A2A server. "
                "Install with: pip install aiohttp"
            )

        app = web.Application()
        app.router.add_post("/rpc", self._rpc_handler)
        app.router.add_get("/health", self._health_handler)
        app.router.add_get("/capabilities", self._capabilities_handler)
        app.router.add_get("/.well-known/a2a", self._discovery_handler)

        runner = web.AppRunner(app)
        await runner.setup()

        self._server = web.TCPSite(runner, self.host, self.port)
        await self._server.start()
        self._running = True

        print(f"A2A Server started on http://{self.host}:{self.port}")

        # Keep running until stopped
        while self._running:
            await asyncio.sleep(1)

    async def stop(self) -> None:
        """Stop A2A server."""
        self._running = False
        if self._server:
            await self._server.stop()

    async def _rpc_handler(self, request) -> web.Response:
        """Handle RPC endpoint."""
        try:
            body = await request.json()
            a2a_request = A2ARequest(**body)
            response = await self.handle_request(a2a_request)
            return web.json_response(response.model_dump())
        except json.JSONDecodeError:
            error_response = A2AResponse.error(
                request_id="unknown",
                code=A2AError.PARSE_ERROR,
                message="Invalid JSON",
            )
            return web.json_response(error_response.model_dump(), status=400)
        except Exception as e:
            error_response = A2AResponse.error(
                request_id="unknown",
                code=A2AError.INTERNAL_ERROR,
                message=str(e),
            )
            return web.json_response(error_response.model_dump(), status=500)

    async def _health_handler(self, request) -> web.Response:
        """Handle health check endpoint."""
        return web.json_response({
            "status": "healthy",
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
        })

    async def _capabilities_handler(self, request) -> web.Response:
        """Handle capabilities endpoint."""
        capabilities = [c.to_dict() for c in self.get_capabilities()]
        return web.json_response({"capabilities": capabilities})

    async def _discovery_handler(self, request) -> web.Response:
        """Handle discovery endpoint."""
        discovery = self.get_discovery_response()
        return web.json_response(discovery.to_dict())


# Simple HTTP server without aiohttp dependency
class SimpleA2AServer:
    """
    Simple A2A server using only standard library.

    For production use, prefer A2AServer with aiohttp.
    """

    def __init__(
        self,
        agent_id: str,
        agent_name: str,
        host: str = "0.0.0.0",
        port: int = 8080,
    ):
        """Initialize simple server."""
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.host = host
        self.port = port
        self._capabilities: Dict[str, AgentCapability] = {}
        self._handlers: Dict[str, Callable] = {}
        self._tasks: Dict[str, TaskState] = {}

    def register_capability(
        self,
        capability: AgentCapability,
        handler: Callable,
    ) -> None:
        """Register a capability."""
        self._capabilities[capability.name] = capability
        self._handlers[capability.name] = handler

    def get_capabilities(self) -> List[AgentCapability]:
        """Get all capabilities."""
        return list(self._capabilities.values())

    async def handle_request(self, request: A2ARequest) -> A2AResponse:
        """Handle incoming request."""
        method = request.method
        params = request.params

        try:
            if method == "discover":
                discovery = {
                    "agent_id": self.agent_id,
                    "agent_name": self.agent_name,
                    "capabilities": [c.to_dict() for c in self.get_capabilities()],
                    "protocol_version": "1.0",
                }
                return A2AResponse.success(request_id=request.id, result=discovery)

            if method == "execute":
                task_name = params.get("task")
                if not task_name or task_name not in self._handlers:
                    return A2AResponse.error(
                        request_id=request.id,
                        code=A2AError.CAPABILITY_NOT_FOUND,
                        message=f"Capability not found: {task_name}",
                    )

                # Execute synchronously for simple server
                handler = self._handlers[task_name]
                task_params = params.get("params", {})

                try:
                    if asyncio.iscoroutinefunction(handler):
                        result = await handler(**task_params)
                    else:
                        result = handler(**task_params)

                    return A2AResponse.success(
                        request_id=request.id,
                        result={"status": "completed", "result": result},
                    )
                except Exception as e:
                    return A2AResponse.error(
                        request_id=request.id,
                        code=A2AError.TASK_EXECUTION_FAILED,
                        message=str(e),
                    )

            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.METHOD_NOT_FOUND,
                message=f"Method not found: {method}",
            )

        except Exception as e:
            return A2AResponse.error(
                request_id=request.id,
                code=A2AError.INTERNAL_ERROR,
                message=str(e),
            )

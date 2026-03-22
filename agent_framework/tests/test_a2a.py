"""
Tests for A2A Protocol.
"""

import pytest

from agent_framework.a2a.types import (
    A2ARequest,
    A2AResponse,
    AgentCapability,
    A2AError,
    DiscoveryResponse,
)
from agent_framework.a2a.client import A2AClient
from agent_framework.a2a.server import A2AServer, SimpleA2AServer


class TestAgentCapability:
    """Tests for AgentCapability."""

    def test_create_capability(self):
        """Test creating a capability."""
        cap = AgentCapability(
            name="test_capability",
            description="A test capability",
            input_schema={"type": "object"},
        )
        assert cap.name == "test_capability"
        assert cap.description == "A test capability"

    def test_to_dict(self):
        """Test capability to dictionary."""
        cap = AgentCapability(
            name="test",
            description="Test",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
        )
        data = cap.to_dict()
        assert data["name"] == "test"
        assert "input_schema" in data


class TestA2ARequest:
    """Tests for A2ARequest."""

    def test_create_request(self):
        """Test creating a request."""
        req = A2ARequest.create(
            method="execute",
            params={"task": "test"},
        )
        assert req.method == "execute"
        assert req.jsonrpc == "2.0"
        assert req.id is not None

    def test_request_with_custom_id(self):
        """Test request with custom ID."""
        req = A2ARequest.create(
            method="test",
            params={},
            request_id="custom-id",
        )
        assert req.id == "custom-id"


class TestA2AResponse:
    """Tests for A2AResponse."""

    def test_success_response(self):
        """Test creating success response."""
        resp = A2AResponse.success(
            request_id="test-id",
            result={"data": "value"},
        )
        assert resp.id == "test-id"
        assert resp.result == {"data": "value"}
        assert resp.error is None

    def test_error_response(self):
        """Test creating error response."""
        resp = A2AResponse.error(
            request_id="test-id",
            code=A2AError.METHOD_NOT_FOUND,
            message="Method not found",
        )
        assert resp.id == "test-id"
        assert resp.error["code"] == A2AError.METHOD_NOT_FOUND
        assert resp.result is None


class TestDiscoveryResponse:
    """Tests for DiscoveryResponse."""

    def test_create_discovery(self):
        """Test creating discovery response."""
        discovery = DiscoveryResponse(
            agent_id="test-agent",
            agent_name="Test Agent",
            capabilities=[],
            endpoints={"rpc": "http://localhost:8080/rpc"},
        )
        assert discovery.agent_id == "test-agent"
        assert discovery.protocol_version == "1.0"

    def test_to_dict(self):
        """Test discovery to dictionary."""
        discovery = DiscoveryResponse(
            agent_id="test",
            agent_name="Test",
            capabilities=[],
        )
        data = discovery.to_dict()
        assert data["agent_id"] == "test"
        assert "capabilities" in data


class TestSimpleA2AServer:
    """Tests for SimpleA2AServer."""

    @pytest.fixture
    def server(self):
        """Create simple server."""
        return SimpleA2AServer(
            agent_id="test-agent",
            agent_name="Test Agent",
        )

    def test_register_capability(self, server):
        """Test registering capability."""
        cap = AgentCapability(
            name="test",
            description="Test capability",
        )

        async def handler(**kwargs):
            return kwargs

        server.register_capability(cap, handler)

        capabilities = server.get_capabilities()
        assert len(capabilities) == 1
        assert capabilities[0].name == "test"

    @pytest.mark.asyncio
    async def test_handle_discover(self, server):
        """Test handling discover request."""
        req = A2ARequest.create(method="discover", params={})
        resp = await server.handle_request(req)

        assert resp.error is None
        assert resp.result["agent_id"] == "test-agent"

    @pytest.mark.asyncio
    async def test_handle_unknown_method(self, server):
        """Test handling unknown method."""
        req = A2ARequest.create(method="unknown_method", params={})
        resp = await server.handle_request(req)

        assert resp.error is not None
        assert resp.error["code"] == A2AError.METHOD_NOT_FOUND

    @pytest.mark.asyncio
    async def test_handle_execute_no_capability(self, server):
        """Test executing non-existent capability."""
        req = A2ARequest.create(
            method="execute",
            params={"task": "nonexistent"},
        )
        resp = await server.handle_request(req)

        assert resp.error is not None
        assert resp.error["code"] == A2AError.CAPABILITY_NOT_FOUND

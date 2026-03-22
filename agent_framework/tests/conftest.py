"""
Test configuration and fixtures.
"""

import pytest


@pytest.fixture(autouse=True)
def mock_env(monkeypatch):
    """Mock environment variables for tests."""
    monkeypatch.setenv("SAFE_SQUID_ALLOWED_DIR", "/tmp")


@pytest.fixture
def sample_text():
    """Sample text for testing."""
    return "Hello, this is a test message."


@pytest.fixture
def sample_pii_text():
    """Sample text with PII for testing."""
    return "Contact me at test@example.com or call 123-456-7890"

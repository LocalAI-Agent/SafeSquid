# Contributing to SafeSquid Agent Framework

Thank you for your interest in contributing to SafeSquid! This document provides guidelines and instructions for contributing.

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Development Setup](#development-setup)
- [Making Changes](#making-changes)
- [Submitting Changes](#submitting-changes)
- [Coding Standards](#coding-standards)
- [Testing](#testing)

## Code of Conduct

- Be respectful and inclusive
- Focus on constructive feedback
- Welcome newcomers and help them learn

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/your-username/SafeSquid.git
   cd SafeSquid
   ```
3. **Add upstream remote**:
   ```bash
   git remote add upstream https://github.com/your-org/SafeSquid.git
   ```

## Development Setup

### Prerequisites

- Python 3.10+
- Poetry (for dependency management)
- Docker & Docker Compose (for integration tests)

### Install Dependencies

```bash
# Install Poetry
curl -sSL https://install.python-poetry.org | python3 -

# Install dependencies
poetry install

# Install pre-commit hooks
poetry run pre-commit install
```

### Start Development Services

```bash
# Start Redis, Milvus, and Ollama
docker-compose -f docker/docker-compose.dev.yml up -d
```

## Making Changes

### Branch Naming

- `feature/description` - New features
- `fix/description` - Bug fixes
- `docs/description` - Documentation changes
- `test/description` - Test additions
- `refactor/description` - Code refactoring

### Commit Messages

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add weather skill with 7-day forecast
fix: resolve memory leak in Redis connection
docs: update API documentation for Agent class
test: add unit tests for safety processor
```

### Creating Pull Requests

1. **Sync with upstream**:
   ```bash
   git fetch upstream
   git rebase upstream/main
   ```

2. **Push your branch**:
   ```bash
   git push origin feature/your-feature
   ```

3. **Open PR on GitHub** with:
   - Clear title following conventional commits
   - Description of changes
   - Reference to related issues
   - Test evidence

## Coding Standards

### Python Style

- Follow [PEP 8](https://pep8.org/)
- Use type hints (PEP 484)
- Maximum line length: 100 characters
- Use double quotes for strings

### Code Organization

```python
# Imports order: standard library → third-party → local
import asyncio
from typing import Any, Dict, List

import httpx
from pydantic import BaseModel

from agent_framework.agent.tools import Tool
```

### Documentation

- Docstrings for all public functions and classes
- Follow Google style for docstrings:
  ```python
  def my_function(param: str, count: int = 0) -> bool:
      """
      Brief description.

      Args:
          param: Parameter description
          count: Count description

      Returns:
          Return value description

      Raises:
          ValueError: When value error occurs
      """
  ```

## Testing

### Running Tests

```bash
# Run all tests
poetry run pytest

# Run with coverage
poetry run pytest --cov=agent_framework

# Run specific test file
poetry run pytest agent_framework/tests/test_safety.py

# Run specific test
poetry run pytest agent_framework/tests/test_safety.py::TestLocalSafetyProcessor::test_detect_email
```

### Writing Tests

- Use pytest fixtures for common setup
- Test both success and error cases
- Mock external services (Redis, Milvus, APIs)
- Aim for high code coverage

Example:
```python
import pytest

from agent_framework.local.safety import LocalSafetyProcessor


class TestLocalSafetyProcessor:
    @pytest.fixture
    def processor(self):
        return LocalSafetyProcessor()

    def test_detect_email(self, processor):
        text = "Contact: test@example.com"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 1
        assert pii_list[0].type == "email"
```

### Integration Tests

For integration tests requiring external services:

```python
@pytest.mark.integration
@pytest.mark.asyncio
async def test_with_redis():
    """Test requiring Redis connection."""
    # Skip if Redis not available
    try:
        await memory.connect()
    except Exception:
        pytest.skip("Redis not available")

    # Test logic...
```

## Areas for Contribution

### High Priority

- [ ] Additional built-in skills (file operations, database queries)
- [ ] Plugin examples and templates
- [ ] MCP server integrations
- [ ] A2A protocol enhancements
- [ ] Performance optimizations

### Documentation

- [ ] API reference documentation
- [ ] Tutorial notebooks
- [ ] Architecture diagrams
- [ ] Deployment guides

### Tests

- [ ] Increase test coverage
- [ ] Add integration tests
- [ ] Add end-to-end tests

## Questions?

- **General questions**: Open a GitHub Discussion
- **Bug reports**: Open a GitHub Issue
- **Security issues**: Email security@your-company.com

## License

By contributing, you agree that your contributions will be licensed under the Apache License 2.0.

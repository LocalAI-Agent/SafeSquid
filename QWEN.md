# SafeSquid - Project Context

## Project Overview

**SafeSquid** is a privacy-enhanced personal AI assistant framework, built as an improvement over OpenClaw. Its core mission is to solve privacy leakage issues in AI assistant frameworks by ensuring sensitive data never leaves the local device in raw form.

### Core Philosophy
- **Local Sanitization**: Sensitive information (emails, phones, addresses, IDs) is identified and replaced with placeholders locally before being sent to cloud LLMs
- **Local Tool Execution**: Built-in tools (file system, calendar) execute in a local sandbox
- **Cloud Reasoning**: Core inference is delegated to cloud models (OpenAI/vLLM/Ollama)
- **MCP Protocol**: External services are connected via Model Context Protocol (MCP)

### Architecture Flow
```
User Input → Local Sanitizer (NER) → Desensitized Text → Cloud LLM → Tool Execution → Response Restoration → User
```

## Tech Stack

| Component | Technology |
|-----------|------------|
| Language | Python 3.10+ |
| Core Framework | LangGraph (ReAct agent loop) |
| LLM Providers | OpenAI, vLLM, Ollama |
| NER Model | dslim/bert-base-NER (lightweight) or Qwen2.5 variants |
| Memory | SQLite + sqlite-vec (vector embeddings) |
| Configuration | PyYAML |
| CLI | Click |
| Validation | Pydantic v2 |
| Testing | pytest, pytest-asyncio |

## Project Structure

```
SafeOcto/
├── safesquid/                  # Main package
│   ├── agent/                  # Core reasoning engine
│   │   ├── loop.py             # LangGraph ReAct agent loop
│   │   ├── context.py          # Prompt builder
│   │   ├── memory.py           # Memory manager (OpenClaw compatible)
│   │   └── skills.py           # Skill loader
│   ├── processor/              # Local safety processor (core privacy layer)
│   │   ├── sanitizer.py        # NER-based sensitive info detection
│   │   ├── mapper.py           # Placeholder mapping with TTL
│   │   ├── executor.py         # Tool execution sandbox
│   │   └── audit.py            # Audit logging
│   ├── providers/              # LLM provider implementations
│   ├── memory/                 # Storage backends
│   │   ├── sqlite/             # Short-term memory
│   │   └── vector/             # Long-term vector memory
│   ├── mcp/                    # MCP client for external services
│   ├── channels/               # Chat channel integrations
│   ├── skills/                 # Skill packages
│   ├── tools/                  # Built-in tools
│   ├── bus/                    # Message routing
│   ├── cron/                   # Scheduled tasks
│   ├── heartbeat/              # Active wake-up system
│   ├── session/                # Session management
│   ├── config/                 # Configuration management
│   ├── cli/                    # Command-line interface
│   └── __init__.py             # Package exports
├── tests/                      # Test suite
│   ├── test_processor.py       # Processor module tests
│   ├── test_memory.py          # Memory system tests
│   ├── test_config.py          # Configuration tests
│   └── test_integration.py     # Integration tests
├── config.example.yaml         # Example configuration
├── docker-compose.yml          # Docker services (Redis, Milvus, Ollama, etc.)
├── pyproject.toml              # Project metadata & dependencies
├── pytest.ini                  # Pytest configuration
└── QUICKSTART.md               # Quick start guide
```

## Key Components

### 1. Sanitizer (`processor/sanitizer.py`)
- Uses NER (Named Entity Recognition) to detect sensitive entities
- Supports multiple modes: `ner` (BERT-based), `qwen1.5b`, `qwen3b`, `qwen7b`
- Regex fallback for common patterns (email, phone, ID numbers)
- Secondary sanitization for external service outputs

### 2. PlaceholderMapper (`processor/mapper.py`)
- Session-isolated placeholder mappings
- TTL-based automatic cleanup (default: 30 minutes)
- Thread-safe with background cleanup thread

### 3. AgentLoop (`agent/loop.py`)
- LangGraph-based state machine for ReAct reasoning
- Supports tool calling with max iteration limits
- Integrates with memory system for context retrieval

### 4. ConfigManager (`config/manager.py`)
- YAML-based configuration with environment variable interpolation
- Validation for all configuration fields

## Building and Running

### Installation

```bash
# Development installation
pip install -e .

# With ML dependencies (for local NER/LLM models)
pip install -e ".[ml]"

# With dev dependencies
pip install -e ".[dev]"
```

### Running

```bash
# Set API key
export OPENAI_API_KEY="your-api-key"

# Initialize configuration
safesquid init --config ./config.yaml

# Run interactive mode
safesquid run --config ./config.yaml --interactive
```

### Testing

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_processor.py -v

# Run with coverage
pytest --cov=safesquid --cov-report=html
```

### Docker (Optional Services)

```bash
# Start supporting services (Redis, Milvus, Ollama, etc.)
docker-compose up -d
```

## Configuration

Key configuration sections in `config.yaml`:

```yaml
# Local processor (privacy layer)
local_processor:
  model: "ner"           # ner | qwen1.5b | qwen3b | qwen7b
  sandbox: true

# Cloud LLM for reasoning
reasoning:
  model: "openai"
  base_url: "https://api.openai.com/v1"
  api_key: ${OPENAI_API_KEY}
  model_name: "gpt-4o"

# Memory system
memory:
  short_term:
    backend: "sqlite"
    path: "./data/short_term.db"
  long_term:
    backend: "sqlite_vec"
    path: "./data/long_term.db"

# Audit logging
audit:
  enabled: true
  path: "./data/audit.db"
```

## Development Conventions

### Code Style
- **Line length**: 100 characters (configured in `pyproject.toml`)
- **Formatter**: Black
- **Linter**: Ruff (E, F, W, I rules)
- **Type checking**: mypy

### Testing Practices
- Test files prefixed with `test_` in `tests/` directory
- Async tests use `pytest-asyncio` with `asyncio_mode = "auto"`
- Fixtures use `tmp_path` for temporary file paths
- Tests cover sanitizer, mapper, executor, and audit logger

### Module Exports
Each module exposes its public API via `__init__.py`:
```python
from .processor import Sanitizer, PlaceholderMapper, ToolExecutor, AuditLogger
from .agent import AgentLoop, MemoryManager
from .config import ConfigManager
```

## Supported Sensitive Entity Types

| Type | Placeholder | Example |
|------|-------------|---------|
| Email | `[EMAIL:1]` | `user@example.com` |
| Phone | `[PHONE:1]` | `13800138000` |
| Person Name | `[PERSON:1]` | `张三` |
| Location/Address | `[ADDRESS:1]` | `北京市朝阳区` |
| ID Number | `[ID:1]` | `110101199001011234` |
| Bank Account | `[BANK:1]` | Account numbers |
| Password | `[PASSWORD:1]` | Passwords |

## Sanitization Modes

| Mode | Model | Memory | Latency | Best For |
|------|-------|--------|---------|----------|
| `ner` | dslim/bert-base-NER | <500MB | <100ms | Low-end devices |
| `qwen1.5b` | Qwen2.5-1.5B-Instruct | 1-2GB | <300ms | Most users |
| `qwen3b` | Qwen2.5-3B-Instruct | ~6GB | <600ms | Balanced accuracy/performance |
| `qwen7b` | Qwen2.5-7B-Instruct | 4-8GB | <500ms | High accuracy needs |

### Qwen Model Comparison

- **Qwen2.5-1.5B-Instruct**: Fastest Qwen mode, suitable for systems with limited GPU memory
- **Qwen2.5-3B-Instruct**: Best balance between accuracy and performance, recommended for GPU users
- **Qwen2.5-7B-Instruct**: Highest accuracy for complex NER tasks, requires more GPU memory

## WSL2 GPU Troubleshooting

If you encounter the error `Failed to initialize NVML: GPU access blocked by the operating system`:

### Solution 1: Restart WSL (Most Common Fix)

1. **In Windows PowerShell (Admin)**, run:
   ```powershell
   wsl --shutdown
   ```

2. **Restart WSL** and open your terminal again

3. **Verify GPU access**:
   ```bash
   nvidia-smi
   ```
   You should see your GPU listed with driver version and memory info

### Solution 2: Reinstall NVIDIA Drivers

If Solution 1 doesn't work:

1. **On Windows**, download and install the latest NVIDIA drivers from:
   - [NVIDIA Driver Downloads](https://www.nvidia.com/Download/index.aspx)

2. **Restart Windows** after installation

3. **In WSL**, verify with:
   ```bash
   nvidia-smi
   ```

### Solution 3: Check WSL2 Version

Ensure you're running WSL2 (not WSL1):

```bash
wsl --list --verbose
```

If needed, convert to WSL2:
```powershell
wsl --set-version <distro-name> 2
```

### Running Tests Without GPU

If GPU is unavailable, the sanitizer will automatically fall back to CPU mode (slower but functional):

```bash
# Test will run on CPU
python test_qwen3b_sanitize.py
```

For faster CPU-only inference, consider using the `ner` mode instead:
```bash
safesquid run --config ./config.yaml  # with local_processor.model: "ner"
```

## Key Design Patterns

1. **Trust Boundary**: Clear separation between local (trusted) and cloud (untrusted) components
2. **Session Isolation**: Placeholder mappings are isolated per session to prevent cross-session data leakage
3. **TTL-based Cleanup**: Automatic expiration of sensitive data mappings
4. **Secondary Sanitization**: Output from external services is sanitized again before being returned to users
5. **Audit Trail**: All operations are logged for traceability

## License

- **Open Source**: AGPL-3.0 (free for personal use)
- **Commercial**: Contact authors for commercial licensing

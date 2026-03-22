# SafeSquid Quick Start

## Installation

### From source (development)

```bash
# Clone the repository
git clone https://github.com/safe-squid/SafeSquid.git
cd SafeSquid

# Install in development mode
pip install -e .

# Install dev dependencies (optional)
pip install -e ".[dev]"
```

### From binary (recommended for users)

```bash
# Download latest release (Linux example)
curl -LO https://github.com/safe-squid/SafeSquid/releases/latest/download/safesquid-linux-amd64
chmod +x safesquid-linux-amd64

# Windows: Download safesquid-windows-amd64.exe
# macOS: Download safesquid-macos-amd64
```

## Configuration

### 1. Initialize configuration

```bash
safesquid init --config ./config.yaml
```

### 2. Set your API key

```bash
export OPENAI_API_KEY="your-api-key-here"
```

### 3. Edit configuration (optional)

Edit `config.yaml` to customize:
- LLM model and provider
- Sanitization mode (ner/qwen1.5b/qwen7b)
- Memory storage paths
- MCP servers

## Usage

### Interactive mode

```bash
safesquid run --config ./config.yaml --interactive
```

Then chat with the assistant:
```
You: Help me send an email to john@example.com
Assistant: [Processes your request with sanitized data]
```

### Command reference

```bash
# Show help
safesquid --help

# Run with config
safesquid run --config ./config.yaml

# Interactive chat
safesquid run --config ./config.yaml --interactive

# Initialize config
safesquid init --output ./config.yaml

# Show version
safesquid version
```

## Sanitization Modes

Choose based on your hardware:

| Mode | Model | Memory | Speed | Best for |
|------|-------|--------|-------|----------|
| `ner` | bert-base-NER | <500MB | <100ms | Low-end devices |
| `qwen1.5b` | Qwen2.5-1.5B | 1-2GB | <300ms | Most users |
| `qwen7b` | Qwen2.5-7B | 4-8GB | <500ms | High-end devices |

Configure in `config.yaml`:
```yaml
local_processor:
  model: "ner"  # Change this
```

## Troubleshooting

### "Configuration file not found"

Use `safesquid init` to create a config file, or specify path with `--config`.

### "API key not set"

Set the `OPENAI_API_KEY` environment variable:
```bash
export OPENAI_API_KEY="your-key"
```

### Slow sanitization

Try the lighter `ner` mode in `config.yaml`:
```yaml
local_processor:
  model: "ner"
```

## Next Steps

1. Read the full README.md for architecture details
2. Configure MCP servers for cloud tools
3. Create custom skills in `skills/user/`
4. Join the community discussions

## Support

- Documentation: README.md
- Issues: https://github.com/safe-squid/SafeSquid/issues
- Discussions: https://github.com/safe-squid/SafeSquid/discussions

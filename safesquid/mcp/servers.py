"""
MCP Servers Configuration

Default MCP server configurations.
"""

# Example MCP server configurations
# Copy and modify these for your own use

MCP_SERVERS = [
    # Example: GitHub MCP Server
    {
        "name": "github",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-github"],
        "env": {
            "GITHUB_PERSONAL_ACCESS_TOKEN": "${GITHUB_TOKEN}",
        },
    },

    # Example: Filesystem MCP Server
    {
        "name": "filesystem",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-filesystem", "/path/to/allowed/files"],
    },

    # Example: PostgreSQL MCP Server
    {
        "name": "postgres",
        "transport": "stdio",
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-postgres", "postgresql://localhost/mydb"],
    },

    # Example: Remote MCP Server via SSE
    {
        "name": "remote-example",
        "transport": "sse",
        "url": "https://your-mcp-server.com/sse",
        "headers": {
            "Authorization": "Bearer ${MCP_API_KEY}",
        },
    },
]

# Default configuration file content
DEFAULT_CONFIG_YAML = """# MCP Servers Configuration

servers:
  # Example: GitHub MCP Server
  - name: github
    transport: stdio
    command: npx
    args:
      - "-y"
      - "@modelcontextprotocol/server-github"
    env:
      GITHUB_PERSONAL_ACCESS_TOKEN: ${GITHUB_TOKEN}

  # Example: Filesystem MCP Server
  - name: filesystem
    transport: stdio
    command: npx
    args:
      - "-y"
      - "@modelcontextprotocol/server-filesystem"
      - "/path/to/allowed/files"

  # Example: Remote MCP Server via SSE
  - name: remote-example
    transport: sse
    url: https://your-mcp-server.com/sse
    headers:
      Authorization: "Bearer ${MCP_API_KEY}"
"""

"""
CLI Main Module

Command-line interface for SafeSquid.
"""

import asyncio
import logging
import sys
from pathlib import Path

import click

from ..config import ConfigManager
from ..processor import Sanitizer, PlaceholderMapper, ToolExecutor, AuditLogger
from ..agent import AgentLoop, MemoryManager
from ..providers import OpenAIProvider


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@click.group()
@click.version_option(version="0.1.0", prog_name="safesquid")
def cli():
    """SafeSquid - Privacy-enhanced personal AI assistant."""
    pass


@cli.command()
@click.option(
    "--config", "-c",
    type=click.Path(exists=True),
    default="./config.yaml",
    help="Path to configuration file"
)
@click.option(
    "--interactive", "-i",
    is_flag=True,
    help="Run in interactive mode"
)
def run(config: str, interactive: bool):
    """
    Run SafeSquid assistant.
    
    Loads configuration and starts the assistant.
    """
    # Load configuration
    config_path = Path(config)
    if not config_path.exists():
        click.echo(f"Error: Configuration file not found: {config}")
        click.echo("Use --config to specify a different path.")
        sys.exit(1)
    
    cfg = ConfigManager(str(config_path))
    
    try:
        cfg.validate()
    except ValueError as e:
        click.echo(f"Error: Invalid configuration: {e}")
        sys.exit(1)
    
    click.echo("SafeSquid starting...")
    click.echo(f"Configuration loaded from: {config_path}")
    click.echo(f"LLM Model: {cfg.get('reasoning.model_name')}")
    click.echo(f"Sanitizer: {cfg.get('local_processor.model')}")
    
    if interactive:
        asyncio.run(run_interactive(cfg))
    else:
        click.echo("Server mode not yet implemented.")
        click.echo("Use --interactive for chat mode.")


async def run_interactive(cfg: ConfigManager):
    """Run interactive chat mode."""
    # Initialize components
    sanitizer = Sanitizer(mode=cfg.get("local_processor.model", "ner"))
    mapper = PlaceholderMapper()
    executor = ToolExecutor()
    audit = AuditLogger(cfg.get("audit.path"))
    memory = MemoryManager(cfg.get("memory.short_term.path"))
    
    # Initialize LLM provider
    llm = OpenAIProvider(
        model_name=cfg.get("reasoning.model_name"),
        base_url=cfg.get("reasoning.base_url"),
        api_key=cfg.get("reasoning.api_key"),
    )
    
    # Initialize agent
    agent = AgentLoop(
        llm_provider=llm.chat,
        memory_manager=memory,
        tool_executor=executor,
    )
    
    click.echo("\nInteractive mode started. Type 'quit' to exit.\n")
    
    session_id = "default"
    
    while True:
        try:
            user_input = click.prompt("You", type=str)
            
            if user_input.lower() in ["quit", "exit", "bye"]:
                click.echo("Goodbye!")
                break
            
            # Sanitize input
            sanitized_input, mapping = sanitizer.sanitize(user_input)
            
            # Store mapping
            for placeholder, info in mapping.items():
                mapper.add_mapping(
                    session_id=session_id,
                    placeholder=placeholder,
                    value=info["value"],
                    category=info["category"],
                )
            
            # Run agent
            with click.progressbar(
                length=1,
                label="Thinking",
                show_eta=False
            ) as bar:
                response = await agent.run(
                    user_input=sanitized_input,
                    session_id=session_id,
                )
                bar.update(1)
            
            # Restore placeholders in response
            final_response = mapper.restore_placeholders(session_id, response)
            
            click.echo(f"\nAssistant: {final_response}\n")
            
        except KeyboardInterrupt:
            click.echo("\nInterrupted. Goodbye!")
            break
        except Exception as e:
            click.echo(f"Error: {e}")
            logger.exception("Error in interactive mode")
    
    # Cleanup
    await llm.close()


@cli.command()
@click.option(
    "--output", "-o",
    type=click.Path(),
    default="./config.yaml",
    help="Output path for configuration file"
)
def init(output: str):
    """
    Initialize a new configuration file.
    
    Creates a sample configuration file at the specified path.
    """
    output_path = Path(output)
    
    if output_path.exists():
        click.confirm(
            f"File {output} already exists. Overwrite?",
            abort=True
        )
    
    sample_config = """# SafeSquid Configuration

# Local Safety Processor
local_processor:
  # Sanitization mode: ner (lightweight) | qwen1.5b | qwen7b
  model: "ner"
  sandbox: true

# Reasoning Engine
reasoning:
  model: "openai"
  base_url: "https://api.openai.com/v1"
  api_key: ${OPENAI_API_KEY}
  model_name: "gpt-4o"

# Memory System
memory:
  short_term:
    backend: "sqlite"
    path: "./data/short_term.db"
  long_term:
    backend: "sqlite_vec"
    path: "./data/long_term.db"

# Audit Log
audit:
  enabled: true
  path: "./data/audit.db"
"""
    
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(sample_config)
    
    click.echo(f"Configuration file created: {output}")
    click.echo("\nNext steps:")
    click.echo("1. Set your API key: export OPENAI_API_KEY=your-key")
    click.echo(f"2. Run: safesquid run --config {output} --interactive")


@cli.command()
def version():
    """Show version information."""
    click.echo("SafeSquid v0.1.0")
    click.echo("Privacy-enhanced personal AI assistant framework")


if __name__ == "__main__":
    cli()

"""
Console Channel

Channel implementation for CLI/console interaction.
Supports both standard and streaming (Gemini CLI mode) responses.
"""

import asyncio
import sys
from typing import Optional, Any

from .base import Channel, Message
from ..core.stream import StreamEvent, StreamEventType


class ConsoleChannel(Channel):
    """
    Console-based channel for CLI interaction.
    
    Provides interactive chat through stdin/stdout.
    """
    
    def __init__(
        self,
        sanitizer: Any,
        mapper: Any,
        agent: Any,
        session_id: Optional[str] = None,
        prompt: str = "You: ",
        response_prefix: str = "Assistant: ",
        exit_commands: Optional[list] = None,
    ):
        """
        Initialize the console channel.
        
        Args:
            sanitizer: Sanitizer instance
            mapper: PlaceholderMapper instance
            agent: AgentLoop instance
            session_id: Optional session ID
            prompt: Input prompt string
            response_prefix: Prefix for responses
            exit_commands: Commands that exit the loop
        """
        super().__init__(sanitizer, mapper, agent, session_id)
        self.prompt = prompt
        self.response_prefix = response_prefix
        self.exit_commands = exit_commands or ["quit", "exit", "bye", "/quit", "/exit"]
        self._running = False
    
    async def receive(self) -> Message:
        """Read from stdin."""
        loop = asyncio.get_event_loop()
        
        # Run input in executor to avoid blocking
        text = await loop.run_in_executor(
            None, 
            lambda: input(self.prompt),
        )
        
        return Message(
            text=text,
            channel="console",
        )
    
    async def send(self, message: str) -> None:
        """Write to stdout."""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: print(f"{self.response_prefix}{message}"),
        )

    async def process_stream(self, raw_message: str) -> None:
        """
        Process message with streaming output (Gemini CLI mode).
        
        Shows:
        - Status indicators ("Thinking...", "Executing tool...")
        - Tool calls and progress
        - Token-by-token output (typewriter effect)
        
        Hides:
        - Thought reasoning process
        - Detailed tool observations
        """
        session_id = self.get_session_id()
        
        # Sanitize input
        sanitized_text, mappings = self.sanitizer.sanitize(raw_message)
        
        # Store mappings
        for placeholder, info in mappings.items():
            self.mapper.add_mapping(
                session_id=session_id,
                placeholder=placeholder,
                value=info["value"],
                category=info["category"],
            )
        
        # Check if agent has streaming support
        if hasattr(self.agent, 'run_stream'):
            # Streaming mode (Gemini CLI style)
            print(f"\n{self.response_prefix}", end="", flush=True)
            
            status_line = None
            current_line = ""
            
            # Import streaming agent types
            from ..core.stream import (
                status_event,
                token_event,
                tool_call_event,
                tool_result_event,
                done_event,
                error_event,
            )
            
            async for event in self.agent.run_stream(
                user_input=sanitized_text,
                session_id=session_id,
            ):
                # Skip hidden events (thoughts, detailed observations)
                if not event.visible:
                    continue
                
                if event.type == StreamEventType.STATUS:
                    # Clear previous status line and print new one
                    if status_line:
                        # Move cursor to beginning of line and clear
                        sys.stdout.write("\r" + " " * len(status_line) + "\r")
                    status_line = f"⚙ {event.data}"
                    sys.stdout.write(status_line)
                    sys.stdout.flush()
                
                elif event.type == StreamEventType.TOOL_CALL:
                    # Show tool call
                    if status_line:
                        sys.stdout.write("\r" + " " * len(status_line) + "\r")
                        status_line = None
                    tool_name = event.data.get("tool_name", "unknown")
                    sys.stdout.write(f"\n🔧 调用工具：{tool_name}\n")
                    sys.stdout.flush()
                
                elif event.type == StreamEventType.TOOL_RESULT:
                    # Show tool result summary
                    summary = event.data.get("summary", "")
                    sys.stdout.write(f"✅ {summary}\n")
                    sys.stdout.flush()
                
                elif event.type == StreamEventType.TOKEN:
                    # Typewriter effect for tokens
                    if status_line:
                        sys.stdout.write("\r" + " " * len(status_line) + "\n")
                        status_line = None
                    sys.stdout.write(event.data)
                    sys.stdout.flush()
                
                elif event.type == StreamEventType.ERROR:
                    # Show error
                    if status_line:
                        sys.stdout.write("\r" + " " * len(status_line) + "\r")
                        status_line = None
                    sys.stdout.write(f"\n❌ 错误：{event.data}\n")
                    sys.stdout.flush()
                
                elif event.type == StreamEventType.DONE:
                    # Stream complete
                    if status_line:
                        sys.stdout.write("\r" + " " * len(status_line) + "\r")
                    sys.stdout.write("\n")
                    sys.stdout.flush()
            
            # Restore placeholders in final output
            # Note: For streaming, we'd need incremental restoration
            # For now, we do a final pass if needed
        
        else:
            # Fallback to non-streaming mode
            response = await self.process(raw_message)
            await self.send(response)
    
    async def run_loop(self) -> None:
        """
        Run the console processing loop.

        Exits when user types an exit command.
        """
        await self.on_start()

        self._running = True

        try:
            while self._running:
                try:
                    # Receive message
                    message = await self.receive()

                    # Check for exit command
                    if message.text.lower().strip() in self.exit_commands:
                        await self.send("Goodbye!")
                        break

                    # Skip empty messages
                    if not message.text.strip():
                        continue

                    # Pre-process
                    preprocessed = self.before_sanitize(message.text)

                    # Process through pipeline (streaming mode)
                    await self.process_stream(preprocessed)

                except asyncio.CancelledError:
                    break
                except EOFError:
                    # Handle Ctrl+D
                    await self.send("\nGoodbye!")
                    break
                except Exception as e:
                    await self.on_error(e)
                    await self.send(f"Error: {e}")
        finally:
            self._running = False
            await self.on_stop()
    
    def stop(self) -> None:
        """Stop the running loop."""
        self._running = False
    
    async def on_start(self) -> None:
        """Called when channel starts."""
        print(f"\nConsole channel started. Session: {self.get_session_id()}")
        print(f"Type 'quit' to exit.\n")
    
    async def on_stop(self) -> None:
        """Called when channel stops."""
        print("\nConsole channel stopped.")


# Import Any for type hints
from typing import Any

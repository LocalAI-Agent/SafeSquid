"""
Console Channel

Channel implementation for CLI/console interaction.
"""

import asyncio
from typing import Optional

from .base import Channel, Message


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
                    
                    # Process through pipeline
                    response = await self.process(preprocessed)
                    
                    # Post-process
                    final_response = self.after_restore(response)
                    
                    # Send response
                    await self.send(final_response)
                    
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

"""
Context Builder

Builds and manages context for the agent.
"""

from typing import Any, Dict, List, Optional


class ContextBuilder:
    """
    Builds context from various sources for the agent.
    
    Features:
    - Memory-based context
    - Plugin system for context enhancement
    - Context compression
    """
    
    def __init__(self):
        self._plugins = []
    
    def add_plugin(self, plugin: Any) -> None:
        """Add a context plugin."""
        self._plugins.append(plugin)
    
    def build(self, 
              session_id: str,
              memory_manager: Any = None,
              user_context: Optional[Dict[str, Any]] = None) -> str:
        """
        Build context for a session.
        
        Args:
            session_id: Session identifier
            memory_manager: Memory manager instance
            user_context: Additional user-provided context
            
        Returns:
            Formatted context string
        """
        context_parts = []
        
        # Get context from memory
        if memory_manager:
            short_term = memory_manager.get_short_term_memory(session_id, limit=5)
            if short_term:
                context_parts.append(f"Recent conversation:\n{short_term}")
            
            profile = memory_manager.get_user_profile(session_id)
            if profile:
                context_parts.append(f"User profile:\n{profile}")
        
        # Add user-provided context
        if user_context:
            context_parts.append(f"Context:\n{user_context}")
        
        # Run plugins
        for plugin in self._plugins:
            plugin_context = plugin.on_build_context(session_id)
            if plugin_context:
                context_parts.append(plugin_context)
        
        return "\n\n".join(context_parts)
    
    def compress(self, context: str, max_length: int = 1000) -> str:
        """
        Compress context to fit within length limit.
        
        Args:
            context: Original context
            max_length: Maximum length
            
        Returns:
            Compressed context
        """
        if len(context) <= max_length:
            return context
        
        # Simple truncation (improve with summarization)
        return context[:max_length] + "..."

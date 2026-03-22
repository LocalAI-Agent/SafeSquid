"""
Tests for the Memory module.
"""

import pytest
import os
from safesquid.memory.sqlite import SQLiteMemory


class TestSQLiteMemory:
    """Tests for the SQLiteMemory class."""
    
    @pytest.fixture
    def memory(self, tmp_path):
        """Create a test memory instance."""
        db_path = tmp_path / "test_memory.db"
        return SQLiteMemory(str(db_path))
    
    def test_add_and_get_message(self, memory):
        """Test adding and retrieving messages."""
        memory.add_message('session1', 'user', 'Hello')
        memory.add_message('session1', 'assistant', 'Hi there!')
        
        messages = memory.get_messages('session1', limit=10)
        
        assert len(messages) == 2
        assert messages[0]['role'] == 'user'
        assert messages[0]['content'] == 'Hello'
    
    def test_get_messages_limit(self, memory):
        """Test message limit."""
        for i in range(10):
            memory.add_message('session1', 'user', f'Message {i}')
        
        messages = memory.get_messages('session1', limit=5)
        
        assert len(messages) == 5
    
    def test_update_and_get_profile(self, memory):
        """Test user profile operations."""
        profile = {'name': 'Test User', 'age': 30}
        memory.update_profile('session1', profile)
        
        retrieved = memory.get_profile('session1')
        
        assert retrieved == profile
    
    def test_add_interaction(self, memory):
        """Test adding interactions."""
        memory.add_interaction('session1', 'What is AI?', 'AI is...')
        
        interactions = memory.get_interactions('session1', limit=5)
        
        assert len(interactions) > 0
        assert interactions[0]['user_input'] == 'What is AI?'
    
    def test_clear_session(self, memory):
        """Test clearing a session."""
        memory.add_message('session1', 'user', 'Hello')
        memory.add_interaction('session1', 'Q', 'A')
        
        memory.clear_session('session1')
        
        messages = memory.get_messages('session1')
        assert len(messages) == 0
    
    def test_preferences(self, memory):
        """Test preference operations."""
        memory.update_preference('session1', 'theme', 'dark')
        
        theme = memory.get_preference('session1', 'theme')
        assert theme == 'dark'
        
        # Test increment
        memory.update_preference('session1', 'count', 1, increment=True)
        memory.update_preference('session1', 'count', 1, increment=True)
        
        # Note: increment updates count but value stays the same
        count = memory.get_preference('session1', 'count')
        assert count == 1

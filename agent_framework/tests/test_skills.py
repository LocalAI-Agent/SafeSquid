"""
Tests for Skills.
"""

import pytest

from agent_framework.skills.builtin import (
    CalculatorSkill,
    DateTimeSkill,
    WeatherSkill,
    WebSearchSkill,
)


class TestCalculatorSkill:
    """Tests for CalculatorSkill."""

    @pytest.fixture
    def skill(self):
        """Create calculator skill."""
        return CalculatorSkill()

    @pytest.mark.asyncio
    async def test_addition(self, skill):
        """Test addition."""
        result = await skill.execute({"expression": "2 + 2"})
        assert result.success is True
        assert result.result == 4

    @pytest.mark.asyncio
    async def test_subtraction(self, skill):
        """Test subtraction."""
        result = await skill.execute({"expression": "10 - 3"})
        assert result.success is True
        assert result.result == 7

    @pytest.mark.asyncio
    async def test_multiplication(self, skill):
        """Test multiplication."""
        result = await skill.execute({"expression": "5 * 6"})
        assert result.success is True
        assert result.result == 30

    @pytest.mark.asyncio
    async def test_division(self, skill):
        """Test division."""
        result = await skill.execute({"expression": "20 / 4"})
        assert result.success is True
        assert result.result == 5.0

    @pytest.mark.asyncio
    async def test_division_by_zero(self, skill):
        """Test division by zero."""
        result = await skill.execute({"expression": "10 / 0"})
        assert result.success is False
        assert "Division by zero" in result.error

    @pytest.mark.asyncio
    async def test_invalid_expression(self, skill):
        """Test invalid expression."""
        result = await skill.execute({"expression": "2 + + 2"})
        assert result.success is False

    @pytest.mark.asyncio
    async def test_unsafe_characters(self, skill):
        """Test unsafe characters rejection."""
        result = await skill.execute({"expression": "2 + 2; rm -rf /"})
        assert result.success is False
        assert "Invalid characters" in result.error

    @pytest.mark.asyncio
    async def test_complex_expression(self, skill):
        """Test complex expression."""
        result = await skill.execute({"expression": "(2 + 3) * 4 - 5"})
        assert result.success is True
        assert result.result == 15


class TestDateTimeSkill:
    """Tests for DateTimeSkill."""

    @pytest.fixture
    def skill(self):
        """Create datetime skill."""
        return DateTimeSkill()

    @pytest.mark.asyncio
    async def test_get_now(self, skill):
        """Test getting current datetime."""
        result = await skill.execute({"operation": "now"})
        assert result.success is True
        assert "datetime" in result.result
        assert "timestamp" in result.result

    @pytest.mark.asyncio
    async def test_get_date(self, skill):
        """Test getting current date."""
        result = await skill.execute({"operation": "date"})
        assert result.success is True
        assert "date" in result.result
        assert "day_of_week" in result.result

    @pytest.mark.asyncio
    async def test_get_time(self, skill):
        """Test getting current time."""
        result = await skill.execute({"operation": "time"})
        assert result.success is True
        assert "time" in result.result


class TestWeatherSkill:
    """Tests for WeatherSkill."""

    @pytest.fixture
    def skill(self):
        """Create weather skill without API key."""
        return WeatherSkill()

    @pytest.mark.asyncio
    async def test_mock_weather(self, skill):
        """Test weather with mock data."""
        result = await skill.execute({"location": "Beijing"})
        assert result.success is True
        assert result.result["location"] == "Beijing"
        assert "note" in result.result  # Indicates mock data

    @pytest.mark.asyncio
    async def test_missing_location(self, skill):
        """Test missing location parameter."""
        result = await skill.execute({})
        assert result.success is False
        assert "required" in result.error.lower()


class TestWebSearchSkill:
    """Tests for WebSearchSkill."""

    @pytest.fixture
    def skill(self):
        """Create web search skill."""
        return WebSearchSkill()

    @pytest.mark.asyncio
    async def test_search(self, skill):
        """Test web search."""
        result = await skill.execute({"query": "Python programming"})
        assert result.success is True
        assert "results" in result.result
        assert len(result.result["results"]) > 0
        assert "note" in result.result  # Indicates mock data

    @pytest.mark.asyncio
    async def test_missing_query(self, skill):
        """Test missing query parameter."""
        result = await skill.execute({})
        assert result.success is False
        assert "required" in result.error.lower()

    @pytest.mark.asyncio
    async def test_num_results_limit(self, skill):
        """Test number of results limit."""
        result = await skill.execute({"query": "test", "num_results": 10})
        assert result.success is True
        # Should be limited by max_results
        assert len(result.result["results"]) <= skill.max_results

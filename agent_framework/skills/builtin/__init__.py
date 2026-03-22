"""
Built-in Skills.

Pre-built skills for common agent capabilities.
"""

import asyncio
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel

from agent_framework.agent.tools import ToolParameter, ToolResult
from agent_framework.skills.base import Skill, SkillCategory


class WeatherSkill(Skill):
    """Weather query skill."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://api.openweathermap.org/data/2.5",
    ):
        """
        Initialize weather skill.

        Args:
            api_key: OpenWeatherMap API key
            base_url: API base URL
        """
        super().__init__(
            name="get_weather",
            description="Get current weather and forecast for a location",
            category=SkillCategory.DATA_RETRIEVAL,
            parameters=[
                ToolParameter(
                    name="location",
                    type="string",
                    description="City name or coordinates (lat,lon)",
                    required=True,
                ),
                ToolParameter(
                    name="days",
                    type="integer",
                    description="Number of forecast days (1-7)",
                    required=False,
                    default=1,
                ),
                ToolParameter(
                    name="units",
                    type="string",
                    description="Units: metric, imperial, or standard",
                    required=False,
                    default="metric",
                    enum=["metric", "imperial", "standard"],
                ),
            ],
        )
        self.api_key = api_key
        self.base_url = base_url

    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """
        Get weather for location.

        Args:
            location: City/location name
            days: Number of days (1-7)
            units: Temperature units

        Returns:
            Weather information
        """
        location = params.get("location")
        days = min(params.get("days", 1), 7)
        units = params.get("units", "metric")

        if not location:
            return ToolResult(
                success=False,
                error="Location parameter is required",
            )

        if not self.api_key:
            # Return mock data if no API key
            return ToolResult(
                success=True,
                result={
                    "location": location,
                    "temperature": 20,
                    "condition": "Partly cloudy",
                    "humidity": 65,
                    "note": "Mock data - configure API key for real weather",
                },
            )

        try:
            async with httpx.AsyncClient() as client:
                # Get current weather
                response = await client.get(
                    f"{self.base_url}/weather",
                    params={
                        "q": location,
                        "appid": self.api_key,
                        "units": units,
                    },
                )
                response.raise_for_status()
                current = response.json()

                # Get forecast
                forecast_response = await client.get(
                    f"{self.base_url}/forecast",
                    params={
                        "q": location,
                        "appid": self.api_key,
                        "units": units,
                    },
                )
                forecast_response.raise_for_status()
                forecast_data = forecast_response.json()

                # Process forecast
                forecast = []
                daily_data = {}
                for item in forecast_data.get("list", [])[: days * 8]:
                    date = item["dt_txt"].split()[0]
                    if date not in daily_data:
                        daily_data[date] = {
                            "date": date,
                            "temp_max": item["main"]["temp_max"],
                            "temp_min": item["main"]["temp_min"],
                            "condition": item["weather"][0]["description"],
                        }
                forecast = list(daily_data.values())

                return ToolResult(
                    success=True,
                    result={
                        "location": current.get("name"),
                        "coordinates": current.get("coord"),
                        "current": {
                            "temperature": current["main"]["temp"],
                            "feels_like": current["main"]["feels_like"],
                            "condition": current["weather"][0]["description"],
                            "humidity": current["main"]["humidity"],
                            "wind_speed": current["wind"]["speed"],
                        },
                        "forecast": forecast,
                    },
                )

        except httpx.HTTPError as e:
            return ToolResult(
                success=False,
                error=f"Weather API error: {str(e)}",
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Failed to get weather: {str(e)}",
            )


class CalculatorSkill(Skill):
    """Calculator skill for mathematical operations."""

    def __init__(self):
        """Initialize calculator skill."""
        super().__init__(
            name="calculate",
            description="Evaluate mathematical expressions",
            category=SkillCategory.COMPUTATION,
            parameters=[
                ToolParameter(
                    name="expression",
                    type="string",
                    description="Mathematical expression to evaluate",
                    required=True,
                ),
            ],
        )

    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """
        Evaluate mathematical expression.

        Args:
            expression: Mathematical expression

        Returns:
            Calculation result
        """
        expression = params.get("expression", "")

        if not expression:
            return ToolResult(
                success=False,
                error="Expression parameter is required",
            )

        # Validate expression - only allow safe characters
        allowed_chars = set("0123456789+-*/.() ")
        if not all(c in allowed_chars for c in expression):
            return ToolResult(
                success=False,
                error="Invalid characters in expression. Only numbers and +-*/.() are allowed",
            )

        try:
            # Safe evaluation using eval with restricted scope
            result = eval(expression, {"__builtins__": {}}, {})
            return ToolResult(
                success=True,
                result={"expression": expression, "result": result},
            )
        except SyntaxError:
            return ToolResult(
                success=False,
                error=f"Invalid expression syntax: {expression}",
            )
        except ZeroDivisionError:
            return ToolResult(
                success=False,
                error="Division by zero",
            )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Calculation error: {str(e)}",
            )


class DateTimeSkill(Skill):
    """Date and time utility skill."""

    def __init__(self):
        """Initialize datetime skill."""
        super().__init__(
            name="get_datetime",
            description="Get current date, time, or perform date calculations",
            category=SkillCategory.UTILITY,
            parameters=[
                ToolParameter(
                    name="operation",
                    type="string",
                    description="Operation: now, date, time, timezone",
                    required=False,
                    default="now",
                    enum=["now", "date", "time", "timezone"],
                ),
                ToolParameter(
                    name="timezone",
                    type="string",
                    description="Timezone (e.g., 'Asia/Shanghai', 'UTC')",
                    required=False,
                    default="UTC",
                ),
            ],
        )

    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """
        Get date/time information.

        Args:
            operation: Type of information to return
            timezone: Timezone for conversion

        Returns:
            Date/time information
        """
        from datetime import datetime, timezone

        operation = params.get("operation", "now")
        tz_name = params.get("timezone", "UTC")

        try:
            now = datetime.now(timezone.utc)

            if operation == "now":
                return ToolResult(
                    success=True,
                    result={
                        "datetime": now.isoformat(),
                        "timestamp": int(now.timestamp()),
                        "timezone": "UTC",
                    },
                )
            elif operation == "date":
                return ToolResult(
                    success=True,
                    result={
                        "date": now.strftime("%Y-%m-%d"),
                        "day_of_week": now.strftime("%A"),
                        "timezone": "UTC",
                    },
                )
            elif operation == "time":
                return ToolResult(
                    success=True,
                    result={
                        "time": now.strftime("%H:%M:%S"),
                        "timezone": "UTC",
                    },
                )
            else:
                return ToolResult(
                    success=True,
                    result={
                        "datetime": now.isoformat(),
                        "timezone": tz_name,
                        "note": "Timezone conversion requires pytz for non-UTC timezones",
                    },
                )

        except Exception as e:
            return ToolResult(
                success=False,
                error=f"DateTime error: {str(e)}",
            )


class WebSearchSkill(Skill):
    """Web search skill."""

    def __init__(
        self,
        search_engine: str = "duckduckgo",
        max_results: int = 5,
    ):
        """
        Initialize web search skill.

        Args:
            search_engine: Search engine to use
            max_results: Maximum number of results
        """
        super().__init__(
            name="web_search",
            description="Search the web for information",
            category=SkillCategory.DATA_RETRIEVAL,
            parameters=[
                ToolParameter(
                    name="query",
                    type="string",
                    description="Search query",
                    required=True,
                ),
                ToolParameter(
                    name="num_results",
                    type="integer",
                    description="Number of results to return",
                    required=False,
                    default=5,
                ),
            ],
        )
        self.search_engine = search_engine
        self.max_results = max_results

    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """
        Search the web.

        Args:
            query: Search query
            num_results: Number of results

        Returns:
            Search results
        """
        query = params.get("query")
        num_results = min(params.get("num_results", 5), self.max_results)

        if not query:
            return ToolResult(
                success=False,
                error="Query parameter is required",
            )

        # Mock search results - in production, integrate with real search API
        return ToolResult(
            success=True,
            result={
                "query": query,
                "results": [
                    {
                        "title": f"Result {i + 1} for '{query}'",
                        "url": f"https://example.com/result/{i + 1}",
                        "snippet": f"This is a mock search result snippet for '{query}'...",
                    }
                    for i in range(num_results)
                ],
                "note": "Mock results - configure search API for real results",
            },
        )


class EmailSkill(Skill):
    """Email sending skill (sensitive)."""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int = 587,
        sender_email: Optional[str] = None,
        sender_password: Optional[str] = None,
    ):
        """
        Initialize email skill.

        Args:
            smtp_host: SMTP server host
            smtp_port: SMTP server port
            sender_email: Sender email address
            sender_password: Sender email password
        """
        super().__init__(
            name="send_email",
            description="Send an email message",
            category=SkillCategory.COMMUNICATION,
            parameters=[
                ToolParameter(
                    name="to",
                    type="string",
                    description="Recipient email address",
                    required=True,
                ),
                ToolParameter(
                    name="subject",
                    type="string",
                    description="Email subject",
                    required=True,
                ),
                ToolParameter(
                    name="body",
                    type="string",
                    description="Email body text",
                    required=True,
                ),
                ToolParameter(
                    name="cc",
                    type="string",
                    description="CC email addresses (comma-separated)",
                    required=False,
                ),
                ToolParameter(
                    name="attachments",
                    type="array",
                    description="List of file paths to attach",
                    required=False,
                ),
            ],
            is_sensitive=True,
        )
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.sender_email = sender_email
        self.sender_password = sender_password

    async def execute(self, params: Dict[str, Any]) -> ToolResult:
        """
        Send email.

        Args:
            to: Recipient email
            subject: Email subject
            body: Email body
            cc: CC emails
            attachments: File attachments

        Returns:
            Send status
        """
        to = params.get("to")
        subject = params.get("subject")
        body = params.get("body")

        if not all([to, subject, body]):
            return ToolResult(
                success=False,
                error="Missing required parameters: to, subject, body",
            )

        if not self.sender_email or not self.sender_password:
            return ToolResult(
                success=False,
                error="Email credentials not configured",
            )

        # Delegate to sensitive executor
        # This is handled by the agent's sensitive tool executor
        return ToolResult(
            success=False,
            error="Email sending requires sensitive tool executor. Use agent.run() for proper handling.",
        )


def get_builtin_skills() -> List[Skill]:
    """
    Get all built-in skills.

    Returns:
        List of built-in skill instances
    """
    return [
        WeatherSkill(),
        CalculatorSkill(),
        DateTimeSkill(),
        WebSearchSkill(),
    ]


def create_skill(name: str, **kwargs) -> Optional[Skill]:
    """
    Factory function to create a skill by name.

    Args:
        name: Skill name
        **kwargs: Skill-specific arguments

    Returns:
        Skill instance or None
    """
    skills_map = {
        "weather": WeatherSkill,
        "calculator": CalculatorSkill,
        "datetime": DateTimeSkill,
        "web_search": WebSearchSkill,
        "email": EmailSkill,
    }

    skill_class = skills_map.get(name.lower())
    if skill_class:
        return skill_class(**kwargs)
    return None

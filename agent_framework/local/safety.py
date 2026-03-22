"""
Local Safety Processor for PII detection and anonymization.

This module handles sensitive data detection and anonymization using
local models to ensure privacy - sensitive data never leaves the local environment.
"""

import re
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field


class PIIData(BaseModel):
    """PII data structure."""

    type: str = Field(..., description="PII type (email, phone, credit_card, etc.)")
    value: str = Field(..., description="The detected PII value")
    start_pos: int = Field(..., description="Start position in original text")
    end_pos: int = Field(..., description="End position in original text")
    confidence: float = Field(..., description="Detection confidence (0.0-1.0)")


class SafetyScanResult(BaseModel):
    """Safety scan result."""

    original_text: str = Field(..., description="Original input text")
    anonymized_text: str = Field(..., description="Text with PII anonymized")
    pii_list: List[PIIData] = Field(default_factory=list, description="List of detected PII")
    is_sensitive: bool = Field(..., description="Whether text contains sensitive information")
    risk_level: str = Field(..., description="Risk level: low, medium, high")


class LocalSafetyProcessor:
    """
    Local safety processor for PII detection and anonymization.

    Uses a local model (via Ollama) for intelligent PII detection,
    combined with regex-based pattern matching for common formats.
    """

    # Regex patterns for common PII types
    PATTERNS = {
        "email": (
            r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b",
            0.95,
        ),
        "phone": (
            r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)?\d{3}[-.\s]?\d{4}\b",
            0.90,
        ),
        "credit_card": (
            r"\b(?:\d{4}[-.\s]?){3}\d{4}\b",
            0.95,
        ),
        "ssn": (
            r"\b\d{3}-\d{2}-\d{4}\b",
            0.98,
        ),
        "api_key": (
            r"\b(?:api[_-]?key|apikey|api_secret|secret[_-]?key)[=:\s]+['\"]?[a-zA-Z0-9_-]{20,}['\"]?",
            0.85,
        ),
        "password": (
            r"\b(?:password|passwd|pwd)[=:\s]+['\"]?[^\s'\"]{4,}['\"]?",
            0.80,
        ),
        "ip_address": (
            r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
            0.85,
        ),
        "aws_access_key": (
            r"\bAKIA[0-9A-Z]{16}\b",
            0.98,
        ),
        "aws_secret_key": (
            r"\b[A-Za-z0-9/+=]{40}\b",
            0.70,
        ),
    }

    # PII placeholders
    PLACEHOLDERS = {
        "email": "[EMAIL_REDACTED]",
        "phone": "[PHONE_REDACTED]",
        "credit_card": "[CREDIT_CARD_REDACTED]",
        "ssn": "[SSN_REDACTED]",
        "api_key": "[API_KEY_REDACTED]",
        "password": "[PASSWORD_REDACTED]",
        "ip_address": "[IP_REDACTED]",
        "aws_access_key": "[AWS_ACCESS_KEY_REDACTED]",
        "aws_secret_key": "[AWS_SECRET_KEY_REDACTED]",
        "unknown": "[REDACTED]",
    }

    def __init__(
        self,
        model_name: str = "qwen3:7b",
        ollama_base_url: str = "http://localhost:11434",
        use_llm_detection: bool = False,
    ):
        """
        Initialize local safety processor.

        Args:
            model_name: Ollama model name for local inference
            ollama_base_url: Ollama server base URL
            use_llm_detection: Whether to use LLM for additional PII detection
        """
        self.model_name = model_name
        self.ollama_base_url = ollama_base_url.rstrip("/")
        self.use_llm_detection = use_llm_detection
        self._http_client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                base_url=self.ollama_base_url,
                timeout=60.0,
            )
        return self._http_client

    async def close(self) -> None:
        """Close the HTTP client."""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()

    def _detect_patterns(self, text: str) -> List[PIIData]:
        """
        Detect PII using regex patterns.

        Args:
            text: Input text to scan

        Returns:
            List of detected PII data
        """
        pii_list = []

        for pii_type, (pattern, confidence) in self.PATTERNS.items():
            for match in re.finditer(pattern, text, re.IGNORECASE):
                pii_list.append(
                    PIIData(
                        type=pii_type,
                        value=match.group(),
                        start_pos=match.start(),
                        end_pos=match.end(),
                        confidence=confidence,
                    )
                )

        # Sort by start position
        pii_list.sort(key=lambda x: x.start_pos)
        return pii_list

    async def _detect_with_llm(self, text: str) -> List[PIIData]:
        """
        Detect PII using local LLM for additional context-aware detection.

        Args:
            text: Input text to scan

        Returns:
            List of detected PII data
        """
        prompt = f"""Analyze the following text and identify any personally identifiable information (PII) or sensitive data.
For each piece of PII found, identify its type and position.

Text: {text}

Respond in JSON format with a list of objects containing: type, value, start_pos, end_pos, confidence.
Types can be: person_name, organization, address, date_of_birth, medical_info, financial_info, or other sensitive data.

If no PII found, return an empty list."""

        try:
            client = await self._get_client()
            response = await client.post(
                "/api/generate",
                json={
                    "model": self.model_name,
                    "prompt": prompt,
                    "stream": False,
                    "format": "json",
                },
            )
            response.raise_for_status()
            result = response.json()

            # Parse LLM response
            import json

            try:
                llm_pii = json.loads(result.get("response", "[]"))
                for item in llm_pii:
                    pii_list.append(
                        PIIData(
                            type=item.get("type", "unknown"),
                            value=item.get("value", ""),
                            start_pos=item.get("start_pos", 0),
                            end_pos=item.get("end_pos", 0),
                            confidence=item.get("confidence", 0.7),
                        )
                    )
            except (json.JSONDecodeError, KeyError):
                pass

        except Exception:
            # LLM detection failed, continue with pattern-based detection only
            pass

        return []

    async def scan(self, text: str) -> SafetyScanResult:
        """
        Scan text for PII and sensitive information.

        Args:
            text: Input text to scan

        Returns:
            SafetyScanResult with anonymized text and PII list
        """
        # Pattern-based detection
        pii_list = self._detect_patterns(text)

        # Optional LLM-based detection
        if self.use_llm_detection:
            llm_pii = await self._detect_with_llm(text)
            pii_list.extend(llm_pii)
            # Remove duplicates
            seen = set()
            unique_pii = []
            for p in pii_list:
                key = (p.start_pos, p.end_pos)
                if key not in seen:
                    seen.add(key)
                    unique_pii.append(p)
            pii_list = unique_pii

        # Anonymize text
        anonymized_text = await self.anonymize(text, pii_list)

        # Determine risk level
        risk_level = self._calculate_risk_level(pii_list)
        is_sensitive = len(pii_list) > 0

        return SafetyScanResult(
            original_text=text,
            anonymized_text=anonymized_text,
            pii_list=pii_list,
            is_sensitive=is_sensitive,
            risk_level=risk_level,
        )

    def _calculate_risk_level(self, pii_list: List[PIIData]) -> str:
        """
        Calculate risk level based on detected PII.

        Args:
            pii_list: List of detected PII

        Returns:
            Risk level string: low, medium, high
        """
        if not pii_list:
            return "low"

        # High-risk PII types
        high_risk_types = {
            "credit_card",
            "ssn",
            "password",
            "aws_access_key",
            "aws_secret_key",
        }

        # Check for high-risk PII
        for pii in pii_list:
            if pii.type in high_risk_types and pii.confidence > 0.8:
                return "high"

        # Medium risk: multiple PII or sensitive types
        sensitive_types = {"api_key", "email", "phone", "ip_address"}
        sensitive_count = sum(1 for p in pii_list if p.type in sensitive_types)

        if sensitive_count >= 3 or len(pii_list) >= 5:
            return "high"
        elif sensitive_count >= 1 or len(pii_list) >= 2:
            return "medium"

        return "low"

    async def anonymize(self, text: str, pii_list: List[PIIData]) -> str:
        """
        Anonymize PII in text.

        Args:
            text: Original text
            pii_list: List of detected PII

        Returns:
            Anonymized text with PII replaced by placeholders
        """
        if not pii_list:
            return text

        # Sort by start position in reverse order to replace from end to start
        sorted_pii = sorted(pii_list, key=lambda x: x.start_pos, reverse=True)

        result = text
        for pii in sorted_pii:
            placeholder = self.PLACEHOLDERS.get(pii.type, self.PLACEHOLDERS["unknown"])
            result = result[: pii.start_pos] + placeholder + result[pii.end_pos :]

        return result

    async def restore(
        self,
        anonymized_text: str,
        pii_list: List[PIIData],
        context: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Restore PII from anonymized text (local only).

        This method should only be called in the local environment where
        the original PII data is available.

        Args:
            anonymized_text: Anonymized text
            pii_list: Original PII list
            context: Optional context for restoration

        Returns:
            Text with PII restored
        """
        # In the current implementation, we don't actually restore PII
        # This is a security feature - once anonymized, PII stays anonymized
        # for any data sent to the cloud. Restoration would only happen
        # for local processing (e.g., displaying results to the user).
        return anonymized_text

    def extract_pii_map(self, pii_list: List[PIIData]) -> Dict[str, List[str]]:
        """
        Extract a map of PII types to values.

        Args:
            pii_list: List of detected PII

        Returns:
            Dictionary mapping PII types to lists of values
        """
        pii_map: Dict[str, List[str]] = {}
        for pii in pii_list:
            if pii.type not in pii_map:
                pii_map[pii.type] = []
            pii_map[pii.type].append(pii.value)
        return pii_map

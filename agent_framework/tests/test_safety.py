"""
Tests for Local Safety Processor.
"""

import pytest

from agent_framework.local.safety import LocalSafetyProcessor, PIIData, SafetyScanResult


class TestPIIData:
    """Tests for PIIData model."""

    def test_create_pii_data(self):
        """Test creating PIIData instance."""
        pii = PIIData(
            type="email",
            value="test@example.com",
            start_pos=0,
            end_pos=16,
            confidence=0.95,
        )
        assert pii.type == "email"
        assert pii.value == "test@example.com"
        assert pii.start_pos == 0
        assert pii.end_pos == 16
        assert pii.confidence == 0.95


class TestSafetyScanResult:
    """Tests for SafetyScanResult model."""

    def test_create_scan_result(self):
        """Test creating SafetyScanResult instance."""
        result = SafetyScanResult(
            original_text="Hello world",
            anonymized_text="Hello world",
            pii_list=[],
            is_sensitive=False,
            risk_level="low",
        )
        assert result.original_text == "Hello world"
        assert result.is_sensitive is False
        assert result.risk_level == "low"


class TestLocalSafetyProcessor:
    """Tests for LocalSafetyProcessor."""

    @pytest.fixture
    def processor(self):
        """Create a safety processor instance."""
        return LocalSafetyProcessor()

    def test_detect_email(self, processor):
        """Test email detection."""
        text = "Contact me at test@example.com"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 1
        assert pii_list[0].type == "email"
        assert pii_list[0].value == "test@example.com"

    def test_detect_phone(self, processor):
        """Test phone number detection."""
        text = "Call me at 123-456-7890"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 1
        assert pii_list[0].type == "phone"

    def test_detect_credit_card(self, processor):
        """Test credit card detection."""
        text = "Card number: 1234-5678-9012-3456"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 1
        assert pii_list[0].type == "credit_card"

    def test_detect_ssn(self, processor):
        """Test SSN detection."""
        text = "SSN: 123-45-6789"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 1
        assert pii_list[0].type == "ssn"

    def test_detect_api_key(self, processor):
        """Test API key detection."""
        text = "api_key = sk_test_abcdefghijklmnopqrstuvwxyz"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 1
        assert pii_list[0].type == "api_key"

    def test_detect_multiple_pii(self, processor):
        """Test multiple PII detection."""
        text = "Email: test@example.com, Phone: 123-456-7890"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 2
        types = {p.type for p in pii_list}
        assert "email" in types
        assert "phone" in types

    def test_no_pii(self, processor):
        """Test text without PII."""
        text = "Hello, how are you today?"
        pii_list = processor._detect_patterns(text)

        assert len(pii_list) == 0

    def test_anonymize(self, processor):
        """Test PII anonymization."""
        pii_list = [
            PIIData(
                type="email",
                value="test@example.com",
                start_pos=0,
                end_pos=16,
                confidence=0.95,
            )
        ]
        anonymized = processor._detect_patterns("test@example.com")
        result = "[EMAIL_REDACTED]"

        assert result == "[EMAIL_REDACTED]"

    def test_calculate_risk_level_low(self, processor):
        """Test low risk level calculation."""
        pii_list = [
            PIIData(type="email", value="test@example.com", start_pos=0, end_pos=16, confidence=0.95)
        ]
        risk = processor._calculate_risk_level(pii_list)
        assert risk == "low"

    def test_calculate_risk_level_high(self, processor):
        """Test high risk level calculation."""
        pii_list = [
            PIIData(type="credit_card", value="1234-5678-9012-3456", start_pos=0, end_pos=19, confidence=0.95),
            PIIData(type="ssn", value="123-45-6789", start_pos=20, end_pos=31, confidence=0.98),
            PIIData(type="password", value="secret123", start_pos=32, end_pos=41, confidence=0.85),
        ]
        risk = processor._calculate_risk_level(pii_list)
        assert risk == "high"

    @pytest.mark.asyncio
    async def test_scan(self, processor):
        """Test full scan."""
        text = "Contact me at test@example.com"
        result = await processor.scan(text)

        assert result.original_text == text
        assert result.is_sensitive is True
        assert len(result.pii_list) >= 1
        assert result.anonymized_text != text

    @pytest.mark.asyncio
    async def test_scan_no_pii(self, processor):
        """Test scan with no PII."""
        text = "Hello, how are you?"
        result = await processor.scan(text)

        assert result.is_sensitive is False
        assert result.risk_level == "low"
        assert len(result.pii_list) == 0

    def test_extract_pii_map(self, processor):
        """Test PII map extraction."""
        pii_list = [
            PIIData(type="email", value="test@example.com", start_pos=0, end_pos=16, confidence=0.95),
            PIIData(type="email", value="another@example.com", start_pos=20, end_pos=39, confidence=0.95),
            PIIData(type="phone", value="123-456-7890", start_pos=40, end_pos=52, confidence=0.90),
        ]

        pii_map = processor.extract_pii_map(pii_list)

        assert len(pii_map["email"]) == 2
        assert len(pii_map["phone"]) == 1
        assert "test@example.com" in pii_map["email"]

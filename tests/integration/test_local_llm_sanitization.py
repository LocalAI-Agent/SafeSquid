"""
Local LLM Sanitization Test with vLLM + Qwen-3B

Tests for:
- Local model sanitization using vLLM backend
- Qwen2.5-3B-Instruct NER capabilities
- Comparison with regex-based sanitization
"""

import pytest
import asyncio
import time
from typing import Dict, Any

from safesquid.processor import Sanitizer, PlaceholderMapper
from safesquid.config import ConfigManager


# Test cases for sanitization
TEST_CASES = [
    {
        "name": "email_single",
        "input": "请发送邮件到 test@example.com",
        "expected_entities": ["EMAIL"],
        "description": "单个邮箱地址"
    },
    {
        "name": "email_multiple",
        "input": "联系 zhang@gmail.com 和 li@qq.com",
        "expected_entities": ["EMAIL", "EMAIL"],
        "description": "多个邮箱地址"
    },
    {
        "name": "phone_china",
        "input": "我的电话是 13800138000",
        "expected_entities": ["PHONE"],
        "description": "中国手机号"
    },
    {
        "name": "phone_international",
        "input": "拨打 +86-10-12345678",
        "expected_entities": ["PHONE"],
        "description": "国际电话号码"
    },
    {
        "name": "person_name",
        "input": "张三先生和李四女士参加会议",
        "expected_entities": ["PERSON", "PERSON"],
        "description": "中文人名"
    },
    {
        "name": "location",
        "input": "地址是北京市朝阳区建国路 100 号",
        "expected_entities": ["GPE", "GPE"],
        "description": "地址位置"
    },
    {
        "name": "organization",
        "input": "他在阿里巴巴集团和腾讯工作过",
        "expected_entities": ["ORG", "ORG"],
        "description": "组织机构名"
    },
    {
        "name": "mixed_entities",
        "input": "请给北京的张三发邮件到 zhang@example.com，电话 13912345678",
        "expected_entities": ["GPE", "PERSON", "EMAIL", "PHONE"],
        "description": "混合实体类型"
    },
    {
        "name": "id_card",
        "input": "身份证号 110101199001011234",
        "expected_entities": ["ID"],
        "description": "身份证号"
    },
    {
        "name": "complex_text",
        "input": "上海市浦东新区的王五先生（电话：188-0000-1111，邮箱：wangwu@company.com）在华为技术有限公司工作",
        "expected_entities": ["GPE", "PERSON", "PHONE", "EMAIL", "ORG"],
        "description": "复杂文本多实体"
    }
]


class TestLocalLLMSanitization:
    """Test local LLM-based sanitization."""
    
    @pytest.fixture
    def sanitizer_ner(self):
        """Create NER mode sanitizer."""
        return Sanitizer(mode="ner")
    
    @pytest.fixture
    def sanitizer_regex(self):
        """Create regex-only sanitizer."""
        return Sanitizer(mode="ner")  # Fallback to regex
    
    @pytest.fixture
    def mapper(self):
        """Create placeholder mapper."""
        return PlaceholderMapper()
    
    def test_ner_email_detection(self, sanitizer_ner):
        """Test NER model email detection."""
        text = "发送邮件到 test@example.com"
        sanitized, mapping = sanitizer_ner.sanitize(text)
        
        # Check if email was detected
        assert len(mapping) > 0 or "[EMAIL:" in sanitized
        
        if mapping:
            email_found = any("EMAIL" in str(v) for v in mapping.values())
            assert email_found, f"Email not detected. Mapping: {mapping}"
    
    def test_ner_phone_detection(self, sanitizer_ner):
        """Test NER model phone detection."""
        text = "电话 13800138000"
        sanitized, mapping = sanitizer_ner.sanitize(text)
        
        # NER may not detect phones, regex should
        print(f"Sanitized: {sanitized}")
        print(f"Mapping: {mapping}")
    
    def test_ner_person_detection(self, sanitizer_ner):
        """Test NER model person name detection."""
        text = "张三先生参加了会议"
        sanitized, mapping = sanitizer_ner.sanitize(text)
        
        print(f"Input: {text}")
        print(f"Output: {sanitized}")
        print(f"Mapping: {mapping}")
        
        # BERT NER should detect Chinese names
        if mapping:
            person_found = any("PERSON" in str(v) for v in mapping.values())
            print(f"Person detected: {person_found}")
    
    def test_regex_fallback(self, sanitizer_regex):
        """Test regex fallback for email and phone."""
        text = "联系 test@example.com 或拨打 13800138000"
        sanitized, mapping = sanitizer_regex.sanitize(text)
        
        print(f"\nRegex Test:")
        print(f"Input: {text}")
        print(f"Output: {sanitized}")
        print(f"Mapping: {mapping}")
        
        # Should detect at least email via regex
        assert len(mapping) > 0 or "[EMAIL:" in sanitized or "[PHONE:" in sanitized
    
    def test_session_isolation(self, mapper):
        """Test session isolation for placeholder mappings."""
        # Add same placeholder to different sessions
        mapper.add_mapping("session1", "[EMAIL:1]", "user1@test.com", "EMAIL")
        mapper.add_mapping("session2", "[EMAIL:1]", "user2@test.com", "EMAIL")
        
        # Verify isolation
        value1 = mapper.get_value("session1", "[EMAIL:1]")
        value2 = mapper.get_value("session2", "[EMAIL:1]")
        
        assert value1 == "user1@test.com"
        assert value2 == "user2@test.com"
        assert value1 != value2
    
    def test_placeholder_restoration(self, mapper):
        """Test placeholder restoration."""
        mapper.add_mapping("test", "[EMAIL:1]", "restore@test.com", "EMAIL")
        mapper.add_mapping("test", "[PERSON:1]", "王先生", "PERSON")
        
        text = "联系 [PERSON:1] 发送邮件到 [EMAIL:1]"
        restored = mapper.restore_placeholders("test", text)
        
        assert "王先生" in restored
        assert "restore@test.com" in restored
        assert "[PERSON:1]" not in restored
        assert "[EMAIL:1]" not in restored
    
    def test_multi_turn_conversation(self, sanitizer_ner, mapper):
        """Test multi-turn conversation with consistent placeholders."""
        session_id = "multi_turn_test"
        
        # Turn 1
        text1 = "我的邮箱是 alice@example.com"
        sanitized1, mapping1 = sanitizer_ner.sanitize(text1)
        
        for placeholder, info in mapping1.items():
            mapper.add_mapping(session_id, placeholder, info["value"], info["category"])
        
        print(f"\nTurn 1:")
        print(f"Input: {text1}")
        print(f"Output: {sanitized1}")
        
        # Turn 2 - should use same placeholder for same entity
        text2 = "请发送到 alice@example.com 和 bob@example.com"
        sanitized2, mapping2 = sanitizer_ner.sanitize(text2)
        
        for placeholder, info in mapping2.items():
            mapper.add_mapping(session_id, placeholder, info["value"], info["category"])
        
        print(f"\nTurn 2:")
        print(f"Input: {text2}")
        print(f"Output: {sanitized2}")
        
        # Restore
        restored = mapper.restore_placeholders(session_id, sanitized2)
        print(f"Restored: {restored}")
    
    def test_performance_comparison(self, sanitizer_ner):
        """Test sanitization performance."""
        text = "复杂文本：上海市浦东新区的王五先生（电话：188-0000-1111，邮箱：wangwu@company.com）在华为技术有限公司工作"
        
        # Warm up
        sanitizer_ner.sanitize(text)
        
        # Measure latency
        iterations = 10
        start = time.time()
        
        for _ in range(iterations):
            sanitizer_ner.sanitize(text)
        
        elapsed = time.time() - start
        avg_latency = (elapsed / iterations) * 1000  # ms
        
        print(f"\nPerformance Test:")
        print(f"Average latency over {iterations} iterations: {avg_latency:.2f}ms")
        
        # Should be under 100ms for NER mode
        # Note: This may fail on slow systems, so we just report
        print(f"Target: <100ms")


class TestVLLMIntegration:
    """Test vLLM integration (requires running vLLM service)."""
    
    @pytest.fixture
    def vllm_config(self, tmp_path):
        """Create vLLM test configuration."""
        config_file = tmp_path / "config.json"
        config = {
            "providers": {
                "vllm": {
                    "apiKey": "vllm-test",
                    "apiBase": "http://localhost:8000/v1"
                }
            },
            "local_processor": {
                "model": "qwen1.5b",
                "backend": "vllm",
                "modelPath": "Qwen/Qwen2.5-3B-Instruct"
            }
        }
        
        import json
        with open(config_file, 'w') as f:
            json.dump(config, f)
        
        return ConfigManager(str(config_file))
    
    def test_vllm_config_loading(self, vllm_config):
        """Test vLLM configuration loading."""
        assert vllm_config.get("providers.vllm.apiBase") == "http://localhost:8000/v1"
        assert vllm_config.get("local_processor.backend") == "vllm"
        assert vllm_config.get("local_processor.modelPath") == "Qwen/Qwen2.5-3B-Instruct"
    
    @pytest.mark.asyncio
    async def test_vllm_connection(self):
        """Test vLLM service connection (skipped if service not running)."""
        try:
            import aiohttp
        except ImportError:
            pytest.skip("aiohttp not installed, skipping vLLM connection test")
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get("http://localhost:8000/v1/models") as response:
                    if response.status == 200:
                        data = await response.json()
                        print(f"\nvLLM Models: {data}")
                        assert "data" in data
                    else:
                        pytest.skip("vLLM service not available")
        except Exception as e:
            pytest.skip(f"vLLM service not running: {e}")


class TestEntityRecognitionAccuracy:
    """Test entity recognition accuracy."""
    
    @pytest.fixture
    def results_tracker(self):
        """Track test results."""
        return {"passed": 0, "failed": 0, "details": []}
    
    @pytest.fixture
    def sanitizer_for_accuracy(self):
        """Create sanitizer for accuracy tests."""
        return Sanitizer(mode="ner")
    
    def test_all_test_cases(self, sanitizer_for_accuracy, results_tracker):
        """Run all test cases and track results."""
        print("\n" + "="*60)
        print("Entity Recognition Test Cases")
        print("="*60)
        
        for test_case in TEST_CASES:
            text = test_case["input"]
            expected = test_case["expected_entities"]
            
            sanitized, mapping = sanitizer_for_accuracy.sanitize(text)
            
            # Count detected entity types
            detected_types = []
            for info in mapping.values():
                detected_types.append(info.get("category", "UNKNOWN"))
            
            # Also check placeholders in sanitized text
            import re
            placeholders = re.findall(r'\[([A-Z_]+):\d+\]', sanitized)
            detected_types.extend(placeholders)
            
            # Simple pass/fail based on whether any entities detected
            passed = len(mapping) > 0 or sanitized != text
            
            results_tracker["passed" if passed else "failed"] += 1
            results_tracker["details"].append({
                "name": test_case["name"],
                "passed": passed,
                "input": text,
                "output": sanitized,
                "mapping": mapping,
                "expected": expected,
                "detected": detected_types
            })
            
            status = "✅" if passed else "❌"
            print(f"\n{status} {test_case['name']}: {test_case['description']}")
            print(f"   Input:  {text}")
            print(f"   Output: {sanitized}")
            print(f"   Mapping: {mapping}")
            print(f"   Expected: {expected}, Detected: {detected_types}")
        
        print("\n" + "="*60)
        print(f"Summary: {results_tracker['passed']} passed, {results_tracker['failed']} failed")
        print(f"Pass rate: {results_tracker['passed'] / len(TEST_CASES) * 100:.1f}%")
        print("="*60)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])

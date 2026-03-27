#!/usr/bin/env python3
"""
Test NER-based sanitization with public datasets
"""

import os
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

from safesquid.processor import Sanitizer

def test_ner_sanitization():
    """Test NER-based sanitization."""
    print("Loading NER model...")
    s = Sanitizer(mode='ner')
    
    test_cases = [
        # English
        ("John Smith works at Google in New York", ["PERSON", "ORGANIZATION", "LOCATION"]),
        ("Email john@example.com or call 123-456-7890", ["EMAIL", "PHONE"]),
        ("Paris is the capital of France", ["LOCATION", "LOCATION"]),
        
        # Chinese
        ("张三在北京的阿里巴巴工作", ["PERSON", "LOCATION", "ORGANIZATION"]),
        ("李四的邮箱是 zhang@gmail.com", ["PERSON", "EMAIL"]),
        ("上海市浦东新区建国路 100 号", ["LOCATION", "LOCATION", "LOCATION"]),
    ]
    
    print("\n=== NER Sanitization Test ===\n")
    
    all_passed = True
    
    for text, expected_types in test_cases:
        sanitized, mapping = s.sanitize(text)
        
        detected_types = [info['category'] for info in mapping.values()]
        
        # Check if all expected types are detected
        passed = all(any(exp in det for det in detected_types) for exp in expected_types)
        all_passed = all_passed and passed
        
        status = "✅" if passed else "⚠️"
        
        print(f"{status} Input: {text}")
        print(f"   Output: {sanitized}")
        print(f"   Expected: {expected_types}")
        print(f"   Detected: {detected_types}")
        print()
    
    print(f"\n=== Summary ===")
    print(f"Total: {len(test_cases)} tests")
    passed_count = sum(1 for text, expected in test_cases 
                       if any(exp in str([info['category'] for info in s.sanitize(text)[1].values()]) 
                             for exp in expected))
    print(f"Passed: {passed_count}/{len(test_cases)}")
    print(f"Status: {'✅ All passed' if all_passed else '⚠️ Some failed'}")

if __name__ == "__main__":
    test_ner_sanitization()

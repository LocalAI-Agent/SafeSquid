#!/usr/bin/env python3
"""
Test Qwen2.5-3B for NER-based sanitization

Uses Qwen2.5-3B-Instruct for Chinese and English NER.
Runs on CPU (slower) or GPU if available.
"""

import os
import time

# Set China mirror for model download
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

import torch
from transformers import AutoModelForTokenClassification, AutoTokenizer, AutoModelForCausalLM
from safesquid.processor import Sanitizer


def test_qwen_ner():
    """Test Qwen2.5-3B for NER task."""
    
    print("=" * 60)
    print("Qwen2.5-3B NER Test")
    print("=" * 60)
    print()
    
    # Check device
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Device: {device}")
    if device == "cpu":
        print("⚠️  Running on CPU (slower). GPU recommended.")
    print()
    
    # Test cases
    test_cases = [
        # English
        "John Smith works at Google in New York. Contact: john@example.com",
        "Apple Inc. is headquartered in Cupertino, California.",
        "Call +1-234-567-8900 or email support@company.com",
        
        # Chinese
        "张三在北京的阿里巴巴工作，邮箱是 zhang@gmail.com",
        "李四住在上海市浦东新区建国路 100 号",
        "腾讯公司总部位于深圳，联系电话 0755-12345678",
        
        # Mixed
        "联系 Wang Li（wang@test.com）讨论北京的项目",
    ]
    
    print("Test Cases:")
    for i, text in enumerate(test_cases, 1):
        print(f"  {i}. {text}")
    print()
    
    # Method 1: Using Qwen for instruction-based NER
    print("=" * 60)
    print("Method 1: Qwen2.5-3B Instruction-based NER")
    print("=" * 60)
    print()
    
    try:
        print("Loading Qwen2.5-3B-Instruct model...")
        print("(This may take 2-5 minutes on first run)")
        print()
        
        model_name = "Qwen/Qwen2.5-3B-Instruct"
        
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            torch_dtype=torch.float32 if device == "cpu" else torch.float16,
            device_map="auto" if device == "cuda" else None,
        )
        
        if device == "cpu":
            model = model.to("cpu")
        
        print(f"✅ Model loaded: {model_name}")
        print()
        
        # Test NER with instruction
        for i, text in enumerate(test_cases[:3], 1):  # Test first 3 cases
            print(f"--- Test {i} ---")
            print(f"Input: {text}")
            
            # Create prompt for NER
            prompt = f"""Identify all named entities in the following text. For each entity, provide:
- Entity text
- Entity type (PERSON, LOCATION, ORGANIZATION, EMAIL, PHONE)

Text: {text}

Output format:
ENTITY: <text> | TYPE: <type>
"""
            
            messages = [
                {"role": "system", "content": "You are a NER assistant. Identify named entities."},
                {"role": "user", "content": prompt}
            ]
            
            # Tokenize and generate
            input_ids = tokenizer.apply_chat_template(
                messages,
                add_generation_prompt=True,
                return_tensors="pt"
            ).to(model.device)
            
            # Generate
            start_time = time.time()
            with torch.no_grad():
                outputs = model.generate(
                    input_ids,
                    max_new_tokens=256,
                    temperature=0.1,
                    do_sample=False,
                )
            elapsed = time.time() - start_time
            
            # Decode response
            response = tokenizer.decode(
                outputs[0][input_ids.shape[1]:],
                skip_special_tokens=True
            ).strip()
            
            print(f"NER Result ({elapsed:.1f}s):")
            print(response)
            print()
            
    except Exception as e:
        print(f"❌ Error loading Qwen model: {e}")
        print("Falling back to BERT NER model...")
        print()
    
    # Method 2: Using Sanitizer with Qwen mode (if implemented)
    print("=" * 60)
    print("Method 2: SafeSquid Sanitizer (BERT fallback)")
    print("=" * 60)
    print()
    
    try:
        sanitizer = Sanitizer(mode='ner')
        
        for i, text in enumerate(test_cases, 1):
            print(f"--- Test {i} ---")
            print(f"Input: {text}")
            
            start_time = time.time()
            sanitized, mapping = sanitizer.sanitize(text)
            elapsed = time.time() - start_time
            
            print(f"Output: {sanitized}")
            print(f"Time: {elapsed:.2f}s")
            print(f"Entities: {len(mapping)} detected")
            for placeholder, info in mapping.items():
                print(f"  {placeholder}: {info['value']} ({info['category']})")
            print()
            
    except Exception as e:
        print(f"❌ Error: {e}")
    
    print("=" * 60)
    print("Test Complete")
    print("=" * 60)


if __name__ == "__main__":
    test_qwen_ner()

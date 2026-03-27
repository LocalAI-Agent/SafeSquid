#!/usr/bin/env python3
"""
Qwen2.5-3B NER Test for SafeSquid

Supports both GPU and CPU execution.
Auto-detects available device and runs NER test.
"""

import os
import sys
import time

# Set China mirror for model download
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer


def check_device():
    """Check available device (GPU or CPU)."""
    if torch.cuda.is_available():
        device = "cuda"
        gpu_name = torch.cuda.get_device_name(0)
        gpu_memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
        print(f"✅ GPU Available: {gpu_name} ({gpu_memory:.1f} GB)")
        return device
    else:
        print("⚠️  GPU not available, using CPU")
        print("   For GPU support in WSL2:")
        print("   1. Install NVIDIA drivers on Windows")
        print("   2. Restart WSL: wsl --shutdown")
        print("   3. Run: nvidia-smi (should work)")
        return "cpu"


def load_qwen_model(device: str):
    """Load Qwen2.5-3B-Instruct model."""
    
    model_name = "Qwen/Qwen2.5-3B-Instruct"
    
    print(f"\nLoading model: {model_name}")
    print("(First run will download ~6GB, may take 5-10 minutes)")
    
    try:
        tokenizer = AutoTokenizer.from_pretrained(model_name)
        
        if device == "cuda":
            model = AutoModelForCausalLM.from_pretrained(
                model_name,
                torch_dtype=torch.float16,
                device_map="auto",
                trust_remote_code=True,
            )
        else:
            # CPU mode - use quantized model for better performance
            model = AutoModelForCausalLM.from_pretrained(
                model_name,
                torch_dtype=torch.float32,
                trust_remote_code=True,
            )
            model = model.to("cpu")
        
        print(f"✅ Model loaded on {device}")
        return tokenizer, model
        
    except Exception as e:
        print(f"❌ Error loading model: {e}")
        print("\nTry installing flash-attn for better GPU support:")
        print("  pip install flash-attn")
        sys.exit(1)


def ner_with_qwen(tokenizer, model, text: str, device: str):
    """Use Qwen for NER task."""
    
    # Create NER prompt
    prompt = f"""请识别以下文本中的所有命名实体，包括：人名、地名、机构名、邮箱、电话号码。

文本：{text}

请按以下格式输出：
实体：[实体文本] | 类型：[实体类型]
"""
    
    messages = [
        {"role": "system", "content": "你是一个命名实体识别助手。"},
        {"role": "user", "content": prompt}
    ]
    
    # Tokenize
    input_ids = tokenizer.apply_chat_template(
        messages,
        add_generation_prompt=True,
        return_tensors="pt"
    )
    
    if device == "cuda":
        input_ids = input_ids.to(model.device)
    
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
    
    # Decode
    response = tokenizer.decode(
        outputs[0][input_ids.shape[1]:],
        skip_special_tokens=True
    ).strip()
    
    return response, elapsed


def test_sanitizer_with_qwen():
    """Test SafeSquid Sanitizer with Qwen backend."""
    
    from safesquid.processor import Sanitizer
    
    print("\n" + "=" * 60)
    print("SafeSquid Sanitizer with Qwen2.5-3B")
    print("=" * 60)
    
    test_cases = [
        # Chinese
        "张三在北京的阿里巴巴工作，邮箱是 zhang@gmail.com",
        "李四住在上海市浦东新区建国路 100 号，电话 138-0000-1111",
        "腾讯公司总部位于深圳，联系电话 0755-12345678",
        
        # English
        "John Smith works at Google in New York. Email: john@example.com",
        "Call +1-234-567-8900 or email support@company.com",
        
        # Mixed
        "联系 Wang Li（wang@test.com）讨论北京的项目",
    ]
    
    # Try Qwen mode if available
    try:
        print("\nTrying Qwen mode...")
        sanitizer = Sanitizer(mode="qwen1.5b")  # Will use Qwen model
        
        for i, text in enumerate(test_cases, 1):
            print(f"\n--- Test {i} ---")
            print(f"Input: {text}")
            
            start_time = time.time()
            sanitized, mapping = sanitizer.sanitize(text)
            elapsed = time.time() - start_time
            
            print(f"Output: {sanitized}")
            print(f"Time: {elapsed:.2f}s")
            print(f"Entities: {len(mapping)} detected")
            for placeholder, info in mapping.items():
                print(f"  {placeholder}: {info['value']} ({info['category']})")
                
    except Exception as e:
        print(f"Qwen mode error: {e}")
        print("Falling back to BERT NER mode...")
        
        sanitizer = Sanitizer(mode="ner")
        
        for i, text in enumerate(test_cases, 1):
            print(f"\n--- Test {i} ---")
            print(f"Input: {text}")
            
            sanitized, mapping = sanitizer.sanitize(text)
            
            print(f"Output: {sanitized}")
            print(f"Entities: {len(mapping)} detected")
            for placeholder, info in mapping.items():
                print(f"  {placeholder}: {info['value']} ({info['category']})")


def main():
    """Main test function."""
    
    print("=" * 60)
    print("Qwen2.5-3B NER Test for SafeSquid")
    print("=" * 60)
    print()
    
    # Check device
    device = check_device()
    print()
    
    # Test 1: Direct Qwen NER
    print("=" * 60)
    print("Test 1: Direct Qwen2.5-3B NER")
    print("=" * 60)
    
    try:
        tokenizer, model = load_qwen_model(device)
        
        test_texts = [
            "张三在北京的阿里巴巴工作",
            "John works at Google in New York",
        ]
        
        for text in test_texts:
            print(f"\nInput: {text}")
            response, elapsed = ner_with_qwen(tokenizer, model, text, device)
            print(f"NER Result ({elapsed:.1f}s):")
            print(response)
            
    except Exception as e:
        print(f"Direct Qwen test error: {e}")
    
    # Test 2: SafeSquid Sanitizer
    test_sanitizer_with_qwen()
    
    print("\n" + "=" * 60)
    print("Test Complete")
    print("=" * 60)


if __name__ == "__main__":
    main()

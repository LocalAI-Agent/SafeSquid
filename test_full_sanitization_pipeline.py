#!/usr/bin/env python3
"""
完整脱敏流水线测试

验证本地 NER 模型脱敏 → 云端 Agent Loop → 响应还原的完整流程

流程：
1. 用户输入（包含敏感信息）
2. 本地 NER 模型识别并替换敏感信息为占位符
3. 脱敏后的文本发送到云端 Agent Loop
4. 云端模型处理并返回响应（仍包含占位符）
5. 本地还原占位符为原始敏感信息
6. 用户看到最终响应

关键设计：
- 敏感信息永远不会以明文形式发送到云端
- 占位符映射存储在本地，会话隔离
"""

import os
import sys
import asyncio
import time
from typing import Dict, List, Tuple

# Set China mirror
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

from safesquid.processor import Sanitizer, PlaceholderMapper
from safesquid.agent import MemoryManager
from safesquid.providers import OpenAIProvider


# =============================================================================
# Mock LLM Provider (模拟云端模型)
# =============================================================================

class MockCloudLLM:
    """模拟云端 LLM，验证脱敏信息不会泄露。"""

    def __init__(self):
        self.call_count = 0
        self.received_messages: List[str] = []

    async def __call__(self, prompt: str) -> str:
        """接收 prompt，记录是否包含敏感信息。"""
        self.call_count += 1
        self.received_messages.append(prompt)

        # 检查是否包含敏感信息
        sensitive_patterns = {
            "邮箱": r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
            "电话": r"\d{3}-?\d{4}-?\d{4}",
            "身份证": r"\d{18}|\d{15}",
        }

        leaks = []
        for name, pattern in sensitive_patterns.items():
            import re
            if re.search(pattern, prompt):
                leaks.append(name)

        if leaks:
            print(f"  ⚠️  警告：云端模型接收到敏感信息：{', '.join(leaks)}")
        else:
            print(f"  ✅ 安全：未检测到敏感信息泄露")

        # 模拟响应（保持占位符）
        return """Thought: I have the answer
Final Answer: 我已经收到了您的请求。我会给 [EMAIL:1] 发送邮件，并拨打 [PHONE:1] 联系您。"""


# =============================================================================
# Full Pipeline Test
# =============================================================================

class SanitizationPipelineTest:
    """完整脱敏流水线测试。"""

    def __init__(self, api_key: str = None, use_real_llm: bool = False):
        # 本地组件
        self.sanitizer = Sanitizer(mode="ner")  # 使用本地 NER 模型
        self.mapper = PlaceholderMapper()
        self.memory = MemoryManager("./data/test_pipeline.db")

        # 云端组件
        if use_real_llm and api_key:
            self.llm = OpenAIProvider(
                model_name="MiniMax-M2.5",
                base_url="https://api.minimaxi.com/v1",
                api_key=api_key,
            )
        else:
            self.llm = MockCloudLLM()

        self.use_real_llm = use_real_llm

    async def run_pipeline(self, user_input: str, session_id: str) -> str:
        """
        运行完整脱敏流水线。

        流程：
        1. 本地脱敏
        2. 存储占位符映射
        3. 发送到云端 Agent
        4. 接收响应
        5. 还原占位符
        """
        print(f"\n用户输入：{user_input}")
        print("-" * 60)

        # Step 1: 本地脱敏
        print("Step 1: 本地 NER 模型脱敏...")
        start = time.time()
        sanitized_text, mapping = self.sanitizer.sanitize(user_input)
        elapsed = (time.time() - start) * 1000
        print(f"  耗时：{elapsed:.1f}ms")
        print(f"  脱敏后：{sanitized_text}")
        print(f"  占位符：{len(mapping)} 个")
        for placeholder, info in mapping.items():
            print(f"    {placeholder} → {info['value']} ({info['category']})")

        # Step 2: 存储占位符映射（会话隔离）
        print("\nStep 2: 存储占位符映射...")
        for placeholder, info in mapping.items():
            self.mapper.add_mapping(
                session_id,
                placeholder,
                info["value"],
                info["category"]
            )
        print(f"  已存储到会话：{session_id}")

        # Step 3: 发送到云端 Agent
        print("\nStep 3: 发送到云端 Agent Loop...")
        if self.use_real_llm:
            messages = [{"role": "user", "content": sanitized_text}]
            response = await self.llm.chat(messages)
        else:
            response = await self.llm(sanitized_text)
        print(f"  云端响应：{response[:100]}...")

        # Step 4: 还原占位符
        print("\nStep 4: 本地还原占位符...")
        final_response = self.mapper.restore_placeholders(session_id, response)
        print(f"  最终响应：{final_response[:100]}...")

        # Step 5: 验证
        print("\nStep 5: 验证...")
        self._verify_security(user_input, sanitized_text, final_response)

        return final_response

    def _verify_security(self, original: str, sanitized: str, restored: str):
        """验证安全性和完整性。"""
        import re

        # 检查脱敏后的文本不包含原始敏感信息
        email_pattern = r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
        phone_pattern = r"\d{3}-?\d{4}-?\d{4}"

        original_emails = set(re.findall(email_pattern, original))
        original_phones = set(re.findall(phone_pattern, original))

        sanitized_emails = set(re.findall(email_pattern, sanitized))
        sanitized_phones = set(re.findall(phone_pattern, sanitized))

        print(f"  原始邮箱：{original_emails}")
        print(f"  脱敏后邮箱：{sanitized_emails}")
        print(f"  原始电话：{original_phones}")
        print(f"  脱敏后电话：{sanitized_phones}")

        if original_emails and not sanitized_emails:
            print("  ✅ 邮箱已正确脱敏")
        elif not original_emails:
            print("  - 无邮箱需要脱敏")
        else:
            print("  ⚠️  邮箱脱敏失败")

        if original_phones and not sanitized_phones:
            print("  ✅ 电话已正确脱敏")
        elif not original_phones:
            print("  - 无电话需要脱敏")
        else:
            print("  ⚠️  电话脱敏失败")

        # 检查还原后的文本包含原始敏感信息
        restored_emails = set(re.findall(email_pattern, restored))
        restored_phones = set(re.findall(phone_pattern, restored))

        if original_emails == restored_emails:
            print("  ✅ 邮箱已正确还原")
        else:
            print("  ⚠️  邮箱还原失败")

        if original_phones == restored_phones:
            print("  ✅ 电话已正确还原")
        else:
            print("  ⚠️  电话还原失败")


# =============================================================================
# Test Cases
# =============================================================================

async def run_tests(use_real_llm: bool = False, api_key: str = None):
    """运行所有测试用例。"""

    print("\n╔" + "=" * 70 + "╗")
    print("║" + " " * 20 + "完整脱敏流水线测试" + " " * 28 + "║")
    print("╚" + "=" * 70 + "╝")
    print()

    if use_real_llm:
        print("使用真实云端模型：MiniMax-M2.5")
    else:
        print("使用 Mock 云端模型（验证脱敏流程）")

    pipeline = SanitizationPipelineTest(api_key=api_key, use_real_llm=use_real_llm)

    # Test Case 1: 邮箱 + 电话
    print("\n" + "=" * 60)
    print("测试用例 1: 邮箱 + 电话脱敏")
    print("=" * 60)
    input1 = "请给 test@example.com 发邮件，或者打电话到 138-0000-1111。"
    await pipeline.run_pipeline(input1, "session_1")

    # Test Case 2: 人名 + 地址
    print("\n" + "=" * 60)
    print("测试用例 2: 人名 + 地址脱敏")
    print("=" * 60)
    input2 = "张三住在北京市朝阳区建国路 100 号。"
    await pipeline.run_pipeline(input2, "session_2")

    # Test Case 3: 多个邮箱
    print("\n" + "=" * 60)
    print("测试用例 3: 多个邮箱脱敏")
    print("=" * 60)
    input3 = "发送邮件至 support@company.com 或 sales@company.com 获取更多信息。"
    await pipeline.run_pipeline(input3, "session_3")

    # Test Case 4: 身份证号
    print("\n" + "=" * 60)
    print("测试用例 4: 身份证号脱敏")
    print("=" * 60)
    input4 = "我的身份证号是 110101199001011234，需要登记。"
    await pipeline.run_pipeline(input4, "session_4")

    # Test Case 5: 混合敏感信息
    print("\n" + "=" * 60)
    print("测试用例 5: 混合敏感信息脱敏")
    print("=" * 60)
    input5 = "联系李明（liming@gmail.com，139-1234-5678）讨论北京的项目。"
    await pipeline.run_pipeline(input5, "session_5")

    # Summary
    print("\n" + "=" * 60)
    print("测试总结")
    print("=" * 60)

    if isinstance(pipeline.llm, MockCloudLLM):
        print(f"\n云端模型调用次数：{pipeline.llm.call_count}")
        print("\n云端接收到的消息检查:")
        for i, msg in enumerate(pipeline.llm.received_messages, 1):
            has_email = "@" in msg
            has_phone = any(c.isdigit() for c in msg)
            print(f"  {i}. {'⚠️  包含敏感信息' if has_email or has_phone else '✅ 安全'}")

    print("\n✅ 完整脱敏流水线测试完成！")
    print()


# =============================================================================
# Main
# =============================================================================

def main():
    import argparse

    parser = argparse.ArgumentParser(description="完整脱敏流水线测试")
    parser.add_argument(
        "--real-llm",
        action="store_true",
        help="使用真实云端 LLM（需要 API Key）"
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="云端 LLM API Key"
    )

    args = parser.parse_args()

    if args.real_llm and not args.api_key:
        # Try environment variable
        args.api_key = os.environ.get("MINIMAX_API_KEY")

        if not args.api_key:
            print("\n⚠️  未提供 API Key，使用 Mock 模式运行")
            print("   如需测试真实云端模型，请设置 --api-key\n")
            args.real_llm = False

    asyncio.run(run_tests(use_real_llm=args.real_llm, api_key=args.api_key))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
SafeSquid 公开数据集脱敏评估脚本 (简化版)

使用更可靠的数据源进行 NER 评估：
- 内置测试语料（无需下载）
- HuggingFace 官方数据集

Usage:
    # 使用内置测试语料（推荐，无需下载）
    python benchmark_simple.py --mode ner

    # 使用 Qwen3B 模型
    python benchmark_simple.py --mode qwen3b --samples 50
"""

import os
import sys
import time
import json
import argparse
from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional, Any
from collections import defaultdict

# Set China mirror for faster model downloads
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

from safesquid.processor import Sanitizer, PlaceholderMapper


# =============================================================================
# Built-in Test Corpus (无需下载)
# =============================================================================

def get_builtin_corpus() -> List[Dict]:
    """返回内置测试语料（涵盖多种场景）"""
    return [
        # 中文 - 人名
        {"text": "张三在北京的阿里巴巴工作，邮箱是 zhang@gmail.com", "entities": [("张三", "PERSON"), ("北京", "LOCATION"), ("阿里巴巴", "ORGANIZATION"), ("zhang@gmail.com", "EMAIL")]},
        {"text": "李四住在上海市浦东新区建国路 100 号", "entities": [("李四", "PERSON"), ("上海市浦东新区建国路 100 号", "LOCATION")]},
        {"text": "王五的身份证号是 110101199001011234", "entities": [("王五", "PERSON"), ("110101199001011234", "ID_NUMBER")]},
        {"text": "腾讯公司总部位于深圳，联系电话 0755-12345678", "entities": [("腾讯公司", "ORGANIZATION"), ("深圳", "LOCATION"), ("0755-12345678", "PHONE")]},
        # 中文 - 多个实体
        {"text": "张三 (13800138000) 和李四 (13900139000) 是同事，都在百度工作", "entities": [("张三", "PERSON"), ("13800138000", "PHONE"), ("李四", "PERSON"), ("13900139000", "PHONE"), ("百度", "ORGANIZATION")]},
        {"text": "发送邮件至 support@company.com 或 sales@company.com 获取更多信息", "entities": [("support@company.com", "EMAIL"), ("sales@company.com", "EMAIL")]},
        # 中文 - 复杂场景
        {"text": "张先生住在北京市朝阳区建国路 88 号 SOHO 现代城 3 号楼 1001 室，邮编 100025", "entities": [("张先生", "PERSON"), ("北京市朝阳区建国路 88 号 SOHO 现代城 3 号楼 1001 室", "LOCATION")]},
        {"text": "银行账户：6222001234567890123，密码 123456", "entities": [("6222001234567890123", "BANK_ACCOUNT"), ("123456", "PASSWORD")]},
        {"text": "华为技术有限公司，地址：深圳市龙岗区坂田华为基地，电话：400-830-8300", "entities": [("华为技术有限公司", "ORGANIZATION"), ("深圳市龙岗区坂田华为基地", "LOCATION"), ("400-830-8300", "PHONE")]},
        # 英文 - 人名
        {"text": "John Smith works at Google in New York. Contact: john@example.com", "entities": [("John Smith", "PERSON"), ("Google", "ORGANIZATION"), ("New York", "LOCATION"), ("john@example.com", "EMAIL")]},
        {"text": "Jane Doe lives at 123 Main Street, Los Angeles. Call her at +1-234-567-8900", "entities": [("Jane Doe", "PERSON"), ("123 Main Street, Los Angeles", "LOCATION"), ("+1-234-567-8900", "PHONE")]},
        {"text": "Apple Inc. is headquartered in Cupertino, California.", "entities": [("Apple Inc.", "ORGANIZATION"), ("Cupertino", "LOCATION"), ("California", "LOCATION")]},
        # 英文 - 学术场景
        {"text": "Dr. Emily Brown from Stanford University published a paper. Email: emily.brown@stanford.edu", "entities": [("Emily Brown", "PERSON"), ("Stanford University", "ORGANIZATION"), ("emily.brown@stanford.edu", "EMAIL")]},
        # 混合语言
        {"text": "联系 Wang Li（wang@test.com）讨论北京的项目", "entities": [("Wang Li", "PERSON"), ("wang@test.com", "EMAIL"), ("北京", "LOCATION")]},
        {"text": "Microsoft 北京研究院的 Liu Yang 教授，邮箱 liu.yang@microsoft.com", "entities": [("Microsoft", "ORGANIZATION"), ("北京", "LOCATION"), ("Liu Yang", "PERSON"), ("liu.yang@microsoft.com", "EMAIL")]},
    ]


# =============================================================================
# Evaluation Logic
# =============================================================================

@dataclass
class EvaluationMetrics:
    """Evaluation metrics for NER."""
    true_positives: int = 0
    false_positives: int = 0
    false_negatives: int = 0

    @property
    def precision(self) -> float:
        if self.true_positives + self.false_positives == 0:
            return 0.0
        return self.true_positives / (self.true_positives + self.false_positives)

    @property
    def recall(self) -> float:
        if self.true_positives + self.false_negatives == 0:
            return 0.0
        return self.true_positives / (self.true_positives + self.false_negatives)

    @property
    def f1_score(self) -> float:
        if self.precision + self.recall == 0:
            return 0.0
        return 2 * (self.precision * self.recall) / (self.precision + self.recall)


def entity_match(predicted: Tuple[str, str], expected: Tuple[str, str]) -> bool:
    """
    Check if a predicted entity matches the expected entity.
    """
    pred_text, pred_type = predicted
    exp_text, exp_type = expected

    # Type must match
    if pred_type != exp_type:
        return False

    # Text matching
    if pred_text == exp_text:
        return True

    # Substring match
    if pred_text in exp_text or exp_text in pred_text:
        return True

    # Partial overlap
    pred_set = set(pred_text.lower())
    exp_set = set(exp_text.lower())
    overlap = len(pred_set & exp_set) / max(len(pred_set), len(exp_set))

    return overlap >= 0.8


def evaluate_sample(
    sanitizer: Sanitizer,
    text: str,
    gold_entities: List[Tuple[str, str]]
) -> Dict:
    """Evaluate a single sample."""
    start_time = time.time()
    sanitized_text, mapping = sanitizer.sanitize(text)
    inference_time = time.time() - start_time

    # Extract predicted entities
    predicted_entities = []
    for placeholder, info in mapping.items():
        pred_text = info.get("value", "")
        pred_type = info.get("category", "")
        if pred_text and pred_type:
            predicted_entities.append((pred_text, pred_type))

    # Compare
    true_positives = []
    false_positives = []
    false_negatives = []

    matched_gold = set()

    for pred in predicted_entities:
        matched = False
        for i, gold in enumerate(gold_entities):
            if i not in matched_gold and entity_match(pred, gold):
                matched = True
                matched_gold.add(i)
                true_positives.append(pred)
                break
        if not matched:
            false_positives.append(pred)

    for i, gold in enumerate(gold_entities):
        if i not in matched_gold:
            false_negatives.append(gold)

    return {
        "text": text,
        "sanitized": sanitized_text,
        "gold": gold_entities,
        "predicted": predicted_entities,
        "tp": true_positives,
        "fp": false_positives,
        "fn": false_negatives,
        "time": inference_time,
    }


# =============================================================================
# Report Generation
# =============================================================================

def generate_report(
    results: List[Dict],
    overall_metrics: EvaluationMetrics,
    type_metrics: Dict[str, EvaluationMetrics],
    mode: str,
    device_info: str
) -> str:
    """Generate detailed report."""
    lines = []
    lines.append("=" * 80)
    lines.append("  SafeSquid 脱敏效果评估报告 (内置测试语料)")
    lines.append("=" * 80)
    lines.append("")
    lines.append(f"模型模式：{mode}")
    lines.append(f"设备：{device_info}")
    lines.append(f"样本数：{len(results)}")
    lines.append("")

    # Overall
    lines.append("-" * 80)
    lines.append("  整体性能")
    lines.append("-" * 80)
    lines.append(f"  真正例 (TP): {overall_metrics.true_positives}")
    lines.append(f"  假正例 (FP): {overall_metrics.false_positives}")
    lines.append(f"  假负例 (FN): {overall_metrics.false_negatives}")
    lines.append("")
    lines.append(f"  精确率 (Precision): {overall_metrics.precision:.2%}")
    lines.append(f"  召回率 (Recall):    {overall_metrics.recall:.2%}")
    lines.append(f"  F1 分数：           {overall_metrics.f1_score:.2%}")
    lines.append("")

    # Per-type
    lines.append("-" * 80)
    lines.append("  按实体类型性能")
    lines.append("-" * 80)
    lines.append(f"  {'类型':<15} {'TP':>4} {'FP':>4} {'FN':>4} | {'精确率':>8} {'召回率':>8} {'F1':>8}")
    lines.append("  " + "-" * 65)

    for etype, m in sorted(type_metrics.items()):
        lines.append(
            f"  {etype:<15} {m.true_positives:>4} {m.false_positives:>4} {m.false_negatives:>4} | "
            f"{m.precision:>8.1%} {m.recall:>8.1%} {m.f1_score:>8.1%}"
        )
    lines.append("")

    # Timing
    lines.append("-" * 80)
    lines.append("  性能分析")
    lines.append("-" * 80)
    times = [r["time"] for r in results]
    lines.append(f"  平均推理时间：{sum(times) / len(times) * 1000:.1f} ms")
    lines.append(f"  最小时间：    {min(times) * 1000:.1f} ms")
    lines.append(f"  最大时间：    {max(times) * 1000:.1f} ms")
    lines.append(f"  吞吐量：      {len(results) / sum(times):.1f} samples/sec")
    lines.append("")

    # Sample results
    lines.append("-" * 80)
    lines.append("  详细结果 (前 5 个错误案例)")
    lines.append("-" * 80)

    failures = [r for r in results if r["fp"] or r["fn"]][:5]
    if failures:
        for i, r in enumerate(failures, 1):
            lines.append(f"\n[案例 {i}]")
            lines.append(f"  原文：{r['text']}")
            lines.append(f"  脱敏后：{r['sanitized']}")
            lines.append(f"  预期实体 ({len(r['gold'])}):")
            for gt, ge in r["gold"]:
                lines.append(f"    - {gt} ({ge})")
            lines.append(f"  检测实体 ({len(r['predicted'])}):")
            for pt, pe in r["predicted"]:
                lines.append(f"    - {pt} ({pe})")
            if r["fp"]:
                lines.append(f"  ⚠ 误报：{r['fp']}")
            if r["fn"]:
                lines.append(f"  ⚠ 漏报：{r['fn']}")
    else:
        lines.append("  ✓ 完美！所有样本都正确识别。")

    lines.append("")
    lines.append("=" * 80)
    lines.append("  评估完成")
    lines.append("=" * 80)

    return "\n".join(lines)


# =============================================================================
# Main
# =============================================================================

def main():
    parser = argparse.ArgumentParser(description="SafeSquid 脱敏效果评估")
    parser.add_argument(
        "--mode",
        type=str,
        choices=["ner", "qwen1.5b", "qwen3b", "qwen7b"],
        default="ner",
        help="脱敏模式 (default: ner)"
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=None,
        help="样本数量 (default: 全部)"
    )
    parser.add_argument(
        "--output",
        type=str,
        default=".",
        help="输出目录 (default: 当前目录)"
    )

    args = parser.parse_args()

    print()
    print("╔" + "=" * 70 + "╗")
    print("║" + " " * 20 + "SafeSquid 脱敏效果评估" + " " * 25 + "║")
    print("╚" + "=" * 70 + "╝")
    print()

    # Load corpus
    print("加载测试语料...")
    corpus = get_builtin_corpus()
    if args.samples:
        corpus = corpus[:args.samples]
    print(f"共 {len(corpus)} 个样本")

    # Initialize sanitizer
    print(f"\n初始化 Sanitizer (模式：{args.mode})...")
    start = time.time()
    sanitizer = Sanitizer(mode=args.mode)
    init_time = time.time() - start
    print(f"初始化完成：{init_time:.2f}s")

    # Device info
    try:
        import torch
        if torch.cuda.is_available():
            device_info = f"GPU ({torch.cuda.get_device_name(0)})"
            model_name = f"{args.mode.upper()} (GPU)"
        else:
            device_info = "CPU"
            model_name = f"{args.mode.upper()} (CPU)"
    except ImportError:
        device_info = "Unknown"
        model_name = args.mode.upper()

    # Run evaluation
    print("\n开始评估...")
    results = []
    overall = EvaluationMetrics()
    type_metrics: Dict[str, EvaluationMetrics] = defaultdict(EvaluationMetrics)

    for i, sample in enumerate(corpus):
        result = evaluate_sample(sanitizer, sample["text"], sample["entities"])
        results.append(result)

        # Update metrics
        overall.true_positives += len(result["tp"])
        overall.false_positives += len(result["fp"])
        overall.false_negatives += len(result["fn"])

        for pt, pe in result["tp"]:
            type_metrics[pe].true_positives += 1
        for pt, pe in result["fp"]:
            type_metrics[pe].false_positives += 1
        for gt, ge in result["fn"]:
            type_metrics[ge].false_negatives += 1

        if (i + 1) % 5 == 0:
            print(f"  进度：{i + 1}/{len(corpus)}")

    # Generate report
    report = generate_report(results, overall, type_metrics, args.mode, device_info)

    print("\n")
    print(report)

    # Save
    os.makedirs(args.output, exist_ok=True)
    report_file = os.path.join(args.output, f"sanitization_report_{args.mode}.txt")
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\n📄 报告已保存：{report_file}")

    json_file = os.path.join(args.output, f"sanitization_results_{args.mode}.json")
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump({
            "mode": args.mode,
            "device": device_info,
            "samples": len(results),
            "overall": {
                "precision": overall.precision,
                "recall": overall.recall,
                "f1_score": overall.f1_score,
            },
            "per_type": {
                k: {"precision": v.precision, "recall": v.recall, "f1_score": v.f1_score}
                for k, v in type_metrics.items()
            },
            "results": results,
        }, f, ensure_ascii=False, indent=2)
    print(f"📊 JSON 已保存：{json_file}")
    print("\n✅ 评估完成!")
    print()


if __name__ == "__main__":
    main()

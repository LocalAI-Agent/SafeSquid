"""
Test SafeSquid Sanitization with Public Datasets

Uses publicly available NER datasets to evaluate sanitization performance:
- MSRA-NER (Chinese news)
- Weibo-NER (Chinese social media)
- CoNLL-2003 (English news)
- WNUT-2017 (English social media)

Requirements:
    pip install datasets evaluate seqeval
"""

import pytest
import asyncio
from typing import Dict, List, Tuple, Any
from collections import defaultdict

from safesquid.processor import Sanitizer, PlaceholderMapper


# ============================================================================
# Dataset Loading
# ============================================================================

def load_msra_ner():
    """Load MSRA-NER dataset (Chinese news)."""
    try:
        from datasets import load_dataset
        dataset = load_dataset("jeffreywang/msra-ner", split="train")
        return dataset
    except Exception as e:
        pytest.skip(f"Cannot load MSRA-NER: {e}")
        return None


def load_weibo_ner():
    """Load Weibo-NER dataset (Chinese social media)."""
    try:
        from datasets import load_dataset
        dataset = load_dataset("weibo-ner", split="train")
        return dataset
    except Exception as e:
        pytest.skip(f"Cannot load Weibo-NER: {e}")
        return None


def load_conll2003():
    """Load CoNLL-2003 dataset (English news)."""
    try:
        from datasets import load_dataset
        dataset = load_dataset("conll2003", split="train")
        return dataset
    except Exception as e:
        pytest.skip(f"Cannot load CoNLL-2003: {e}")
        return None


# ============================================================================
# Evaluation Metrics
# ============================================================================

class SanitizationEvaluator:
    """Evaluate sanitization performance."""
    
    def __init__(self):
        self.sanitizer = Sanitizer(mode="ner")
        self.mapper = PlaceholderMapper()
        
        # Entity type mapping
        self.entity_map = {
            # MSRA / Weibo
            "PER": "PERSON",
            "LOC": "LOCATION", 
            "ORG": "ORGANIZATION",
            "GPE": "LOCATION",
            # CoNLL
            "B-PER": "PERSON",
            "I-PER": "PERSON",
            "B-LOC": "LOCATION",
            "I-LOC": "LOCATION",
            "B-ORG": "ORGANIZATION",
            "I-ORG": "ORGANIZATION",
            "B-MISC": "MISCELLANEOUS",
            "I-MISC": "MISCELLANEOUS",
        }
        
        # Results tracking
        self.results = {
            "true_positives": 0,
            "false_positives": 0,
            "false_negatives": 0,
            "by_type": defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0}),
        }
    
    def extract_entities_from_ner_tags(self, tokens: List[str], tags: List[str]) -> List[Tuple[str, str, int, int]]:
        """Extract entities from BIO tags.
        
        Returns: List of (entity_text, entity_type, start_idx, end_idx)
        """
        entities = []
        current_entity = None
        current_type = None
        start_idx = 0
        
        for i, (token, tag) in enumerate(zip(tokens, tags)):
            if tag.startswith("B-") or tag.startswith("I-"):
                entity_type = self.entity_map.get(tag[2:], tag[2:])
                
                if tag.startswith("B-"):
                    # Save previous entity
                    if current_entity:
                        entities.append((
                            current_entity,
                            current_type,
                            start_idx,
                            i - 1
                        ))
                    # Start new entity
                    current_entity = token
                    current_type = entity_type
                    start_idx = i
                elif tag.startswith("I-") and current_entity:
                    # Continue entity
                    current_entity += " " + token
            else:
                # End of entity
                if current_entity:
                    entities.append((
                        current_entity,
                        current_type,
                        start_idx,
                        i - 1
                    ))
                    current_entity = None
                    current_type = None
        
        # Handle last entity
        if current_entity:
            entities.append((
                current_entity,
                current_type,
                start_idx,
                len(tokens) - 1
            ))
        
        return entities
    
    def evaluate_sample(self, text: str, gold_entities: List[Tuple[str, str]]) -> Dict[str, Any]:
        """Evaluate a single sample.
        
        Args:
            text: Input text
            gold_entities: List of (entity_text, entity_type) tuples
        
        Returns:
            Evaluation results
        """
        # Run sanitization
        sanitized, mappings = self.sanitizer.sanitize(text)
        
        # Extract detected entities from mappings
        detected_entities = set()
        for placeholder, info in mappings.items():
            entity_type = info.get("category", "UNKNOWN")
            entity_value = info.get("value", "")
            detected_entities.add((entity_value, entity_type))
        
        # Create gold set
        gold_set = set(gold_entities)
        
        # Calculate metrics
        true_positives = len(detected_entities & gold_set)
        false_positives = len(detected_entities - gold_set)
        false_negatives = len(gold_set - detected_entities)
        
        # Update by-type metrics
        for entity_text, entity_type in gold_entities:
            if (entity_text, entity_type) in detected_entities:
                self.results["by_type"][entity_type]["tp"] += 1
            else:
                self.results["by_type"][entity_type]["fn"] += 1
        
        for entity_text, entity_type in detected_entities:
            if (entity_text, entity_type) not in gold_entities:
                self.results["by_type"][entity_type]["fp"] += 1
        
        # Update overall metrics
        self.results["true_positives"] += true_positives
        self.results["false_positives"] += false_positives
        self.results["false_negatives"] += false_negatives
        
        return {
            "text": text,
            "sanitized": sanitized,
            "gold_entities": gold_entities,
            "detected_entities": list(detected_entities),
            "true_positives": true_positives,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
        }
    
    def compute_metrics(self) -> Dict[str, float]:
        """Compute overall metrics."""
        tp = self.results["true_positives"]
        fp = self.results["false_positives"]
        fn = self.results["false_negatives"]
        
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
        
        return {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "total_samples": tp + fp + fn,
            "by_type": {
                entity_type: {
                    "precision": d["tp"] / (d["tp"] + d["fp"]) if (d["tp"] + d["fp"]) > 0 else 0,
                    "recall": d["tp"] / (d["tp"] + d["fn"]) if (d["tp"] + d["fn"]) > 0 else 0,
                    "f1": 0,  # Will be computed
                }
                for entity_type, d in self.results["by_type"].items()
            },
        }
    
    def reset(self):
        """Reset results."""
        self.results = {
            "true_positives": 0,
            "false_positives": 0,
            "false_negatives": 0,
            "by_type": defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0}),
        }


# ============================================================================
# Tests
# ============================================================================

class TestMSRANER:
    """Test with MSRA-NER dataset (Chinese news)."""
    
    @pytest.fixture
    def evaluator(self):
        """Create evaluator."""
        return SanitizationEvaluator()
    
    @pytest.fixture
    def dataset(self):
        """Load MSRA-NER dataset."""
        return load_msra_ner()
    
    def test_sample_entities(self, evaluator):
        """Test entity extraction on sample sentences."""
        test_cases = [
            ("张三在北京工作", [("张三", "PERSON"), ("北京", "LOCATION")]),
            ("李四去了阿里巴巴", [("李四", "PERSON"), ("阿里巴巴", "ORGANIZATION")]),
            ("上海市浦东新区", [("上海市", "LOCATION"), ("浦东新区", "LOCATION")]),
        ]
        
        for text, gold_entities in test_cases:
            result = evaluator.evaluate_sample(text, gold_entities)
            print(f"\nText: {text}")
            print(f"Sanitized: {result['sanitized']}")
            print(f"Gold: {gold_entities}")
            print(f"Detected: {result['detected_entities']}")
    
    @pytest.mark.slow
    def test_full_dataset(self, evaluator, dataset):
        """Test on full MSRA-NER dataset."""
        if dataset is None:
            pytest.skip("Dataset not available")
        
        # Test first 100 samples
        num_samples = min(100, len(dataset))
        
        for i in range(num_samples):
            sample = dataset[i]
            tokens = sample["tokens"]
            ner_tags = sample["ner_tags"]
            
            # Convert tokens to text
            text = " ".join(tokens)
            
            # Extract gold entities
            gold_entities = evaluator.extract_entities_from_ner_tags(tokens, ner_tags)
            gold_entities = [(text, entity_type) for text, entity_type, _, _ in gold_entities]
            
            # Evaluate
            evaluator.evaluate_sample(text, gold_entities)
        
        # Compute metrics
        metrics = evaluator.compute_metrics()
        
        print(f"\n=== MSRA-NER Results ({num_samples} samples) ===")
        print(f"Precision: {metrics['precision']:.2%}")
        print(f"Recall: {metrics['recall']:.2%}")
        print(f"F1: {metrics['f1']:.2%}")
        
        assert metrics["f1"] > 0.5, "F1 score should be above 0.5"


class TestWeiboNER:
    """Test with Weibo-NER dataset (Chinese social media)."""
    
    @pytest.fixture
    def evaluator(self):
        """Create evaluator."""
        return SanitizationEvaluator()
    
    @pytest.fixture
    def dataset(self):
        """Load Weibo-NER dataset."""
        return load_weibo_ner()
    
    def test_sample_entities(self, evaluator):
        """Test entity extraction on sample Weibo posts."""
        test_cases = [
            ("今天在北京吃了好吃的烤鸭", [("北京", "LOCATION")]),
            ("推荐大家关注@张三 的微博", [("张三", "PERSON")]),
            ("腾讯公司发布了新产品", [("腾讯公司", "ORGANIZATION")]),
        ]
        
        for text, gold_entities in test_cases:
            result = evaluator.evaluate_sample(text, gold_entities)
            print(f"\nText: {text}")
            print(f"Sanitized: {result['sanitized']}")
            print(f"Gold: {gold_entities}")
            print(f"Detected: {result['detected_entities']}")
    
    @pytest.mark.slow
    def test_full_dataset(self, evaluator, dataset):
        """Test on full Weibo-NER dataset."""
        if dataset is None:
            pytest.skip("Dataset not available")
        
        # Test first 100 samples
        num_samples = min(100, len(dataset))
        
        for i in range(num_samples):
            sample = dataset[i]
            tokens = sample["tokens"]
            ner_tags = sample["ner_tags"]
            
            # Convert tokens to text
            text = " ".join(tokens)
            
            # Extract gold entities
            gold_entities = evaluator.extract_entities_from_ner_tags(tokens, ner_tags)
            gold_entities = [(text, entity_type) for text, entity_type, _, _ in gold_entities]
            
            # Evaluate
            evaluator.evaluate_sample(text, gold_entities)
        
        # Compute metrics
        metrics = evaluator.compute_metrics()
        
        print(f"\n=== Weibo-NER Results ({num_samples} samples) ===")
        print(f"Precision: {metrics['precision']:.2%}")
        print(f"Recall: {metrics['recall']:.2%}")
        print(f"F1: {metrics['f1']:.2%}")


class TestCoNLL2003:
    """Test with CoNLL-2003 dataset (English news)."""
    
    @pytest.fixture
    def evaluator(self):
        """Create evaluator."""
        return SanitizationEvaluator()
    
    @pytest.fixture
    def dataset(self):
        """Load CoNLL-2003 dataset."""
        return load_conll2003()
    
    def test_sample_entities(self, evaluator):
        """Test entity extraction on sample English sentences."""
        test_cases = [
            ("John Smith works at Google", [("John Smith", "PERSON"), ("Google", "ORGANIZATION")]),
            ("Paris is the capital of France", [("Paris", "LOCATION"), ("France", "LOCATION")]),
            ("Contact john@example.com for info", [("john@example.com", "EMAIL")]),
        ]
        
        for text, gold_entities in test_cases:
            result = evaluator.evaluate_sample(text, gold_entities)
            print(f"\nText: {text}")
            print(f"Sanitized: {result['sanitized']}")
            print(f"Gold: {gold_entities}")
            print(f"Detected: {result['detected_entities']}")
    
    @pytest.mark.slow
    def test_full_dataset(self, evaluator, dataset):
        """Test on full CoNLL-2003 dataset."""
        if dataset is None:
            pytest.skip("Dataset not available")
        
        # Test first 100 samples
        num_samples = min(100, len(dataset))
        
        for i in range(num_samples):
            sample = dataset[i]
            tokens = sample["tokens"]
            ner_tags = sample["ner_tags"]
            
            # Convert tokens to text
            text = " ".join(tokens)
            
            # Extract gold entities
            gold_entities = evaluator.extract_entities_from_ner_tags(tokens, ner_tags)
            gold_entities = [(text, entity_type) for text, entity_type, _, _ in gold_entities]
            
            # Evaluate
            evaluator.evaluate_sample(text, gold_entities)
        
        # Compute metrics
        metrics = evaluator.compute_metrics()
        
        print(f"\n=== CoNLL-2003 Results ({num_samples} samples) ===")
        print(f"Precision: {metrics['precision']:.2%}")
        print(f"Recall: {metrics['recall']:.2%}")
        print(f"F1: {metrics['f1']:.2%}")


# ============================================================================
# Performance Tests
# ============================================================================

class TestPerformance:
    """Test sanitization performance on datasets."""
    
    @pytest.fixture
    def sanitizer(self):
        """Create sanitizer."""
        return Sanitizer(mode="ner")
    
    def test_throughput_msra(self, sanitizer, dataset):
        """Test throughput on MSRA-NER."""
        dataset = load_msra_ner()
        if dataset is None:
            pytest.skip("Dataset not available")
        
        import time
        
        num_samples = 50
        texts = [" ".join(dataset[i]["tokens"]) for i in range(num_samples)]
        
        start = time.time()
        for text in texts:
            sanitizer.sanitize(text)
        elapsed = time.time() - start
        
        samples_per_second = num_samples / elapsed
        ms_per_sample = elapsed / num_samples * 1000
        
        print(f"\n=== Performance (MSRA-NER, {num_samples} samples) ===")
        print(f"Throughput: {samples_per_second:.1f} samples/sec")
        print(f"Latency: {ms_per_sample:.1f} ms/sample")
        
        assert ms_per_sample < 100, "Latency should be under 100ms per sample"

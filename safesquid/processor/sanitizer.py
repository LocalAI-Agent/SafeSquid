"""
Sensitive Information Sanitizer

Uses NER (Named Entity Recognition) to identify and replace sensitive information
with semantic placeholders like [EMAIL:1], [PHONE:1], etc.

Supports:
- Local NER model (dslim/bert-base-NER)
- Local LLM models via vLLM/Ollama (Qwen, etc.)
"""

import os
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass


@dataclass
class Entity:
    """Represents a detected sensitive entity."""
    text: str
    entity_type: str
    start: int
    end: int


class Sanitizer:
    """
    Sanitizes sensitive information in text using ONLY local models.

    NO regex patterns are used - all detection is done by ML models.

    Supports multiple modes:
    - ner: Lightweight NER model (dslim/bert-base-NER, fast, <500MB memory)
    - qwen1.5b: Qwen2.5-1.5B-Instruct (balanced, 1-2GB memory)
    - qwen3b: Qwen2.5-3B-Instruct (improved accuracy, ~6GB memory)
    - qwen7b: Qwen2.5-7B-Instruct (high accuracy, 4-8GB memory)
    - vllm: Local vLLM server for instruction-based NER
    - ollama: Local Ollama server for instruction-based NER
    """

    # Sensitive entity types and their placeholder prefixes
    ENTITY_TYPES = {
        "EMAIL": "EMAIL",
        "PHONE": "PHONE",
        "PERSON": "PERSON",
        "LOCATION": "ADDRESS",
        "ID_NUMBER": "ID",
        "BANK_ACCOUNT": "BANK",
        "PASSWORD": "PASSWORD",
        "ORGANIZATION": "ORG",
    }

    # Local LLM model configurations
    LOCAL_LLM_MODELS = {
        "qwen1.5b": "Qwen/Qwen2.5-1.5B-Instruct",
        "qwen3b": "Qwen/Qwen2.5-3B-Instruct",
        "qwen7b": "Qwen/Qwen2.5-7B-Instruct",
    }

    def __init__(
        self,
        mode: str = "ner",
        vllm_base_url: Optional[str] = None,
        ollama_base_url: Optional[str] = None,
        ollama_model: Optional[str] = None,
    ):
        """
        Initialize the sanitizer.

        Args:
            mode: Sanitization mode
                - "ner": BERT-based NER model (default)
                - "qwen1.5b", "qwen3b", "qwen7b": Local Qwen models
                - "vllm": Use vLLM server
                - "ollama": Use Ollama server
            vllm_base_url: vLLM server URL (e.g., "http://localhost:8000/v1")
            ollama_base_url: Ollama server URL (e.g., "http://localhost:11434")
            ollama_model: Ollama model name (e.g., "qwen2.5:3b")
        """
        self.mode = mode
        self._model = None
        self._tokenizer = None
        self._device = None
        self._vllm_base_url = vllm_base_url
        self._ollama_base_url = ollama_base_url
        self._ollama_model = ollama_model or "qwen2.5:3b"

        if mode == "ner":
            self._load_ner_model()
        elif mode in self.LOCAL_LLM_MODELS:
            self._load_local_llm(mode)
        elif mode == "vllm":
            self._setup_vllm()
        elif mode == "ollama":
            self._setup_ollama()

    def _load_ner_model(self):
        """Load lightweight NER model for sanitization."""
        try:
            from transformers import AutoTokenizer, AutoModelForTokenClassification
            from transformers import pipeline

            # Load lightweight NER model
            model_name = "dslim/bert-base-NER"
            self._tokenizer = AutoTokenizer.from_pretrained(model_name)
            self._model = AutoModelForTokenClassification.from_pretrained(model_name)
            self._ner_pipeline = pipeline(
                "ner",
                model=self._model,
                tokenizer=self._tokenizer,
                aggregation_strategy="simple",
                ignore_labels=[]  # Don't ignore any labels
            )
            print(f"✅ NER model loaded: {model_name}")
        except ImportError:
            print("❌ Error: transformers not installed. Please install with: pip install transformers")
            self._model = None
        except Exception as e:
            print(f"❌ Error loading NER model: {e}")
            self._model = None

    def _load_local_llm(self, mode: str):
        """
        Load local LLM model for instruction-based NER.

        Args:
            mode: Model mode - "qwen1.5b", "qwen3b", or "qwen7b"
        """
        try:
            import torch
            from transformers import AutoTokenizer, AutoModelForCausalLM

            model_name = self.LOCAL_LLM_MODELS.get(mode)
            if not model_name:
                raise ValueError(f"Unknown mode: {mode}")

            # Set China mirror for faster downloads
            os.environ.setdefault('HF_ENDPOINT', 'https://hf-mirror.com')

            # Detect device
            if torch.cuda.is_available():
                self._device = "cuda"
                gpu_name = torch.cuda.get_device_name(0)
                gpu_memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
                print(f"✅ GPU Available: {gpu_name} ({gpu_memory:.1f} GB)")
            else:
                self._device = "cpu"
                print("⚠️  GPU not available, using CPU (slower)")

            print(f"Loading {model_name}...")
            print("(First run will download model, may take several minutes)")

            # Load tokenizer
            self._tokenizer = AutoTokenizer.from_pretrained(model_name)

            # Load model with appropriate dtype
            if self._device == "cuda":
                self._model = AutoModelForCausalLM.from_pretrained(
                    model_name,
                    torch_dtype=torch.float16,
                    device_map="auto",
                    trust_remote_code=True,
                )
            else:
                self._model = AutoModelForCausalLM.from_pretrained(
                    model_name,
                    torch_dtype=torch.float32,
                    trust_remote_code=True,
                )
                self._model = self._model.to("cpu")

            print(f"✅ Model loaded: {model_name} on {self._device}")

        except ImportError:
            print("❌ Error: transformers or torch not installed")
            self._model = None
        except Exception as e:
            print(f"❌ Error loading model: {e}")
            self._model = None

    def _setup_vllm(self):
        """Setup vLLM server connection."""
        if not self._vllm_base_url:
            self._vllm_base_url = "http://localhost:8000/v1"
        print(f"✅ vLLM configured: {self._vllm_base_url}")
        print("   Make sure vLLM server is running with a suitable model")

    def _setup_ollama(self):
        """Setup Ollama server connection."""
        if not self._ollama_base_url:
            self._ollama_base_url = "http://localhost:11434"
        print(f"✅ Ollama configured: {self._ollama_base_url} (model: {self._ollama_model})")
        print("   Make sure Ollama server is running")
    
    def sanitize(self, text: str) -> Tuple[str, Dict[str, dict]]:
        """
        Sanitize sensitive information in text.
        
        Args:
            text: Input text to sanitize
            
        Returns:
            Tuple of (sanitized_text, placeholder_mapping)
            - sanitized_text: Text with sensitive info replaced by placeholders
            - placeholder_mapping: Dict mapping placeholders to original values
        """
        entities = self._detect_entities(text)
        return self._replace_entities(text, entities)
    
    def _detect_entities(self, text: str) -> List[Entity]:
        """
        Detect sensitive entities in text using ONLY local models.

        NO regex patterns are used - all detection is done by ML models.

        Args:
            text: Input text

        Returns:
            List of detected Entity objects
        """
        entities = []

        # Mode 1: Local LLM (Qwen etc.) - instruction-based NER
        if self._model is not None and self.mode in self.LOCAL_LLM_MODELS:
            entities = self._local_llm_detect(text)

        # Mode 2: BERT-based NER model
        elif self._model is not None and self.mode == "ner":
            entities = self._ner_detect(text)

        # Mode 3: vLLM server
        elif self.mode == "vllm":
            entities = self._vllm_detect(text)

        # Mode 4: Ollama server
        elif self.mode == "ollama":
            entities = self._ollama_detect(text)

        return entities

    def _ner_detect(self, text: str) -> List[Entity]:
        """Detect entities using BERT-based NER model."""
        entities = []
        try:
            ner_results = self._ner_pipeline(text)
            for result in ner_results:
                entity_type = self._map_ner_type(result.get("entity_group", ""))
                if entity_type:
                    entities.append(Entity(
                        text=result["word"],
                        entity_type=entity_type,
                        start=result["start"],
                        end=result["end"]
                    ))
        except Exception as e:
            print(f"NER model error: {e}")
        return entities

    def _local_llm_detect(self, text: str) -> List[Entity]:
        """
        Detect entities using local LLM (Qwen etc.).

        Uses instruction-based prompting for NER task.
        """
        import torch

        entities = []

        # Create NER prompt
        prompt = f"""请识别以下文本中的所有敏感信息，包括：人名、地名、机构名、邮箱、电话号码、身份证号。

文本：{text}

请按以下 JSON 格式输出（仅输出 JSON 数组）：
[{{"text": "实体文本", "type": "PERSON|LOCATION|ORGANIZATION|EMAIL|PHONE|ID_NUMBER"}}]"""

        messages = [
            {"role": "system", "content": "你是一个命名实体识别助手。识别文本中的敏感信息。"},
            {"role": "user", "content": prompt}
        ]

        try:
            # Tokenize
            input_ids = self._tokenizer.apply_chat_template(
                messages,
                add_generation_prompt=True,
                return_tensors="pt"
            )

            if self._device == "cuda":
                input_ids = input_ids.to(self._model.device)

            # Generate
            with torch.no_grad():
                outputs = self._tokenizer.batch_decode(
                    self._model.generate(
                        input_ids,
                        max_new_tokens=512,
                        temperature=0.1,
                        do_sample=False,
                    ),
                    skip_special_tokens=True
                )[0]

            # Parse JSON response
            entities = self._parse_llm_ner_response(outputs, text)

        except Exception as e:
            print(f"Local LLM NER error: {e}")

        return entities

    def _vllm_detect(self, text: str) -> List[Entity]:
        """Detect entities using vLLM server."""
        import httpx
        import json

        entities = []

        # Create NER prompt
        prompt = f"""请识别以下文本中的所有敏感信息：人名、地名、机构名、邮箱、电话号码、身份证号。
文本：{text}
输出 JSON 格式：[{{"text": "实体", "type": "PERSON|LOCATION|ORGANIZATION|EMAIL|PHONE|ID_NUMBER"}}]"""

        messages = [
            {"role": "system", "content": "你是一个命名实体识别助手。"},
            {"role": "user", "content": prompt}
        ]

        try:
            payload = {
                "model": "default",  # vLLM uses whatever model is loaded
                "messages": messages,
                "max_tokens": 512,
                "temperature": 0.1,
            }

            response = httpx.post(
                f"{self._vllm_base_url}/chat/completions",
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            result = response.json()

            llm_output = result["choices"][0]["message"]["content"]
            entities = self._parse_llm_ner_response(llm_output, text)

        except Exception as e:
            print(f"vLLM NER error: {e}")

        return entities

    def _ollama_detect(self, text: str) -> List[Entity]:
        """Detect entities using Ollama server."""
        import httpx
        import json

        entities = []

        # Create NER prompt
        prompt = f"""请识别以下文本中的所有敏感信息：人名、地名、机构名、邮箱、电话号码、身份证号。
文本：{text}
输出 JSON 格式：[{{"text": "实体", "type": "PERSON|LOCATION|ORGANIZATION|EMAIL|PHONE|ID_NUMBER"}}]"""

        try:
            payload = {
                "model": self._ollama_model,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": 512,
                }
            }

            response = httpx.post(
                f"{self._ollama_base_url}/api/generate",
                json=payload,
                timeout=30.0
            )
            response.raise_for_status()
            result = response.json()

            llm_output = result.get("response", "")
            entities = self._parse_llm_ner_response(llm_output, text)

        except Exception as e:
            print(f"Ollama NER error: {e}")

        return entities

    def _parse_llm_ner_response(self, llm_output: str, original_text: str) -> List[Entity]:
        """Parse LLM NER response to extract entities."""
        import json
        import re

        entities = []

        # Try to extract JSON array from response
        json_match = re.search(r'\[.*\]', llm_output, re.DOTALL)
        if json_match:
            try:
                results = json.loads(json_match.group())
                for item in results:
                    entity_type = item.get("type", "").upper()
                    entity_text = item.get("text", "")
                    if entity_text and entity_type:
                        mapped_type = self._map_llm_entity_type(entity_type)
                        if mapped_type:
                            start = original_text.find(entity_text)
                            if start != -1:
                                entities.append(Entity(
                                    text=entity_text,
                                    entity_type=mapped_type,
                                    start=start,
                                    end=start + len(entity_text)
                                ))
            except (json.JSONDecodeError, KeyError) as e:
                print(f"Failed to parse LLM NER response: {e}")

        return entities

    def _map_llm_entity_type(self, entity_type: str) -> Optional[str]:
        """Map LLM entity types to our standard types."""
        mapping = {
            "PERSON": "PERSON",
            "PER": "PERSON",
            "人名": "PERSON",
            "LOCATION": "LOCATION",
            "LOC": "LOCATION",
            "GPE": "LOCATION",
            "地名": "LOCATION",
            "地址": "LOCATION",
            "ORGANIZATION": "ORGANIZATION",
            "ORG": "ORGANIZATION",
            "机构名": "ORGANIZATION",
            "公司": "ORGANIZATION",
            "EMAIL": "EMAIL",
            "邮箱": "EMAIL",
            "PHONE": "PHONE",
            "电话": "PHONE",
            "手机号": "PHONE",
            "ID_NUMBER": "ID_NUMBER",
            "身份证号": "ID_NUMBER",
            "ID": "ID_NUMBER",
            "BANK_ACCOUNT": "BANK_ACCOUNT",
            "银行卡": "BANK_ACCOUNT",
            "PASSWORD": "PASSWORD",
            "密码": "PASSWORD",
        }
        return mapping.get(entity_type.upper())
    
    def _map_ner_type(self, ner_type: str) -> Optional[str]:
        """Map NER model output to our entity types."""
        mapping = {
            "EMAIL": "EMAIL",
            "PHONE": "PHONE",
            "PERSON": "PERSON",
            "LOC": "LOCATION",
            "LOCATION": "LOCATION",
            "GPE": "LOCATION",
            "ORG": "ORGANIZATION",
            "MISC": "ORGANIZATION",  # Map miscellaneous to organization as fallback
        }
        return mapping.get(ner_type.upper())

    def _replace_entities(self, text: str, entities: List[Entity]) -> Tuple[str, Dict[str, dict]]:
        """
        Replace entities with placeholders.
        
        Args:
            text: Original text
            entities: List of detected entities
            
        Returns:
            Tuple of (sanitized_text, placeholder_mapping)
        """
        # Sort entities by position (reverse) to replace from end to start
        sorted_entities = sorted(entities, key=lambda e: e.start, reverse=True)
        
        mapping = {}
        sanitized = text
        
        for i, entity in enumerate(sorted_entities):
            placeholder = f"[{entity.entity_type}:{i+1}]"
            mapping[placeholder] = {
                "value": entity.text,
                "category": entity.entity_type,
            }
            sanitized = sanitized[:entity.start] + placeholder + sanitized[entity.end:]
        
        return sanitized, mapping
    
    def sanitize_output(self, text: str, existing_mapping: Dict[str, dict]) -> Tuple[str, Dict[str, dict]]:
        """
        Sanitize output from external services (二次脱敏).
        
        This detects new sensitive information that wasn't in the original mapping.
        
        Args:
            text: Text from external service
            existing_mapping: Existing placeholder mapping
            
        Returns:
            Tuple of (sanitized_text, updated_mapping)
        """
        # First, detect new entities
        new_entities = self._detect_entities(text)
        
        # Filter out entities that are already in the mapping
        filtered_entities = []
        for entity in new_entities:
            is_duplicate = False
            for placeholder, info in existing_mapping.items():
                if info.get("value") == entity.text:
                    is_duplicate = True
                    break
            if not is_duplicate:
                filtered_entities.append(entity)
        
        # Replace new entities
        if filtered_entities:
            return self._replace_entities(text, filtered_entities)
        
        return text, existing_mapping

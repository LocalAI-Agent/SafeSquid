"""
Sensitive Information Sanitizer

Uses NER (Named Entity Recognition) to identify and replace sensitive information
with semantic placeholders like [EMAIL:1], [PHONE:1], etc.
"""

import re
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
    Sanitizes sensitive information in text.
    
    Supports multiple modes:
    - ner: Lightweight NER model (fast, <500MB memory)
    - llm: Local LLM for complex cases (accurate, 4-8GB memory)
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
    }
    
    # Regex patterns for quick detection (fallback/optimization)
    PATTERNS = {
        "EMAIL": r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
        "PHONE": r'\b(?:\+?(\d{1,3}))?[-. (]*(\d{3})[-. )]*(\d{3})[-. ]*(\d{4})\b',
        "ID_NUMBER": r'\b\d{18}|\d{15}\b',  # Chinese ID card
    }
    
    def __init__(self, mode: str = "ner"):
        """
        Initialize the sanitizer.
        
        Args:
            mode: Sanitization mode - "ner" (default) or "llm"
        """
        self.mode = mode
        self._model = None
        self._tokenizer = None
        
        if mode == "ner":
            self._load_ner_model()
    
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
                aggregation_strategy="simple"
            )
        except ImportError:
            print("Warning: transformers not installed. Using regex-only mode.")
            self._model = None
    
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
        """Detect sensitive entities in text."""
        entities = []

        # Try NER model first
        if self._model is not None and self.mode == "ner":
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

        # Always use regex patterns as complement (not just fallback)
        regex_entities = self._regex_detect(text)
        
        # Merge entities, avoiding duplicates
        existing_texts = {e.text for e in entities}
        for entity in regex_entities:
            if entity.text not in existing_texts:
                entities.append(entity)
                existing_texts.add(entity.text)

        return entities
    
    def _map_ner_type(self, ner_type: str) -> Optional[str]:
        """Map NER model output to our entity types."""
        mapping = {
            "EMAIL": "EMAIL",
            "PHONE": "PHONE",
            "PERSON": "PERSON",
            "LOC": "LOCATION",
            "LOCATION": "LOCATION",
            "ORG": "ORGANIZATION",
            "MISC": "MISC",
        }
        return mapping.get(ner_type.upper())
    
    def _regex_detect(self, text: str) -> List[Entity]:
        """Detect entities using regex patterns."""
        entities = []
        
        for entity_type, pattern in self.PATTERNS.items():
            for match in re.finditer(pattern, text):
                entities.append(Entity(
                    text=match.group(),
                    entity_type=entity_type,
                    start=match.start(),
                    end=match.end()
                ))
        
        return entities
    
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

from __future__ import annotations

import os
from pathlib import Path

from .base import EntityDetector
from ..models import Detection


class _TransformersLocalNER(EntityDetector):
    """NER adapter for an audited model directory already present on disk.

    The runtime always uses local_files_only=True. Model setup is deliberately a
    separate, explicit operation so no CV-processing command can download data.
    """

    environment_variable: str
    model_name = "local-transformers-model"
    entity_map = {
        "PER": "PERSON_NAME", "PERSON": "PERSON_NAME",
        "ORG": "ORGANIZATION", "ORGANIZATION": "ORGANIZATION",
        "LOC": "LOCATION", "GPE": "LOCATION", "LOCATION": "LOCATION",
    }

    def __init__(self) -> None:
        self.available = False
        self._pipeline = None
        configured_path = os.environ.get(self.environment_variable)
        if not configured_path:
            return
        try:
            model_path = Path(configured_path).resolve(strict=True)
            if not model_path.is_dir():
                return
            from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline
            from transformers.utils import logging as transformers_logging
            transformers_logging.set_verbosity_error()
            tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
            model = AutoModelForTokenClassification.from_pretrained(model_path, local_files_only=True)
            self._pipeline = pipeline("token-classification", model=model, tokenizer=tokenizer, aggregation_strategy="simple", device=-1)
            self.available = True
        except (ImportError, OSError, ValueError):
            self._pipeline = None
            self.available = False

    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        if not self.available or self._pipeline is None:
            return []
        try:
            entities = self._pipeline(text)
        except Exception:
            # A broken/incompatible model must never allow approval.
            self.available = False
            return []
        findings: list[Detection] = []
        for entity in entities:
            label = str(entity.get("entity_group", entity.get("entity", ""))).upper().removeprefix("B-").removeprefix("I-")
            entity_type = self.entity_map.get(label)
            start, end = entity.get("start"), entity.get("end")
            if entity_type and isinstance(start, int) and isinstance(end, int) and start < end:
                findings.append(Detection(start=start, end=end, entity_type=entity_type, confidence=float(entity.get("score", 0.0)), source=self.model_name))
        return findings


class VietnameseEntityDetector(_TransformersLocalNER):
    environment_variable = "CV_PRIVACY_VI_NER_MODEL"
    model_name = "undertheseanlp-vietnamese-ner"


class EnglishEntityDetector(_TransformersLocalNER):
    environment_variable = "CV_PRIVACY_EN_NER_MODEL"
    model_name = "dslim-bert-base-ner"

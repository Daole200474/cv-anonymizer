from __future__ import annotations

from abc import ABC, abstractmethod
from ..models import Detection


class EntityDetector(ABC):
    available: bool = False

    @abstractmethod
    def detect(self, text: str, context: dict | None = None) -> list[Detection]:
        """Return offsets into the original text; never retain input text."""

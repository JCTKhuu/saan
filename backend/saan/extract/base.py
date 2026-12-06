from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class ExtractedField:
    name: str
    value: str
    confidence: float  # 0..1
    page: int | None = None
    snippet: str | None = None

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be within [0, 1]")


@dataclass(frozen=True)
class ExtractionResult:
    extractor_name: str
    extractor_version: str
    fields: list[ExtractedField] = field(default_factory=list)


class Extractor(Protocol):
    name: str
    version: str

    def extract(self, text: str) -> ExtractionResult: ...

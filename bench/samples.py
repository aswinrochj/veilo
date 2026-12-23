"""The truth format shared by the generators and the evaluator: one JSON object per line."""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, model_validator

from veilo.models import Entity


class Span(BaseModel):
    start: int
    end: int
    entity: Entity


class Sample(BaseModel):
    text: str
    spans: list[Span]
    kind: Literal["positive", "hard_negative"]
    source: str  # where it came from, such as "json" or "loghub/HDFS"
    category: str  # what it tests, such as "IN_PAN" or "order_id"
    context: bool  # True if a word describing the value is present

    @model_validator(mode="after")
    def check(self) -> "Sample":
        if (self.kind == "positive") != bool(self.spans):
            raise ValueError("positives need spans and hard negatives must have none")
        if any(not 0 <= s.start < s.end <= len(self.text) for s in self.spans):
            raise ValueError("span is outside the text")
        return self


def save(path: Path, samples: Iterable[Sample]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(s.model_dump_json() + "\n" for s in samples), encoding="utf-8")


def load(path: Path) -> list[Sample]:
    with path.open(encoding="utf-8") as lines:
        return [Sample(**json.loads(line)) for line in lines]

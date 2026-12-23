"""Shared behaviour for all Veilo recognizers."""

import re
from typing import ClassVar

from presidio_analyzer import Pattern, PatternRecognizer, RecognizerResult
from presidio_analyzer.nlp_engine import NlpArtifacts

from veilo.config import VeiloConfig
from veilo.models import Entity

# A match must not touch another letter or digit, so we never report part of a longer ID.
NOT_AFTER_ALNUM = r"(?<![A-Za-z0-9])"
NOT_BEFORE_ALNUM = r"(?![A-Za-z0-9])"


def normalise(value: str) -> str:
    """Remove spaces and hyphens, and use capital letters."""
    return re.sub(r"[\s-]", "", value).upper()


def has_mixed_case(value: str) -> bool:
    """IDs are written ABCDE or abcde. Mixed case usually means a token or a hash."""
    return value != value.upper() and value != value.lower()


class VeiloRecognizer(PatternRecognizer):
    """A Presidio recognizer that chooses its own score.

    Presidio's validate_result() can only answer yes (score 1.0) or no (score 0). We need values
    in between, so subclasses implement score_match() instead.
    """

    ENTITY: ClassVar[Entity]
    REGEX: ClassVar[str]
    BASE_SCORE: ClassVar[float]
    CONTEXT: ClassVar[tuple[str, ...]]

    def __init__(self, config: VeiloConfig | None = None) -> None:
        self.config = config or VeiloConfig()
        super().__init__(
            supported_entity=self.ENTITY.value,
            name=type(self).__name__,
            patterns=[Pattern(self.ENTITY.value, self.REGEX, self.BASE_SCORE)],
            context=list(self.CONTEXT),
        )
        self._compiled = re.compile(self.REGEX, re.ASCII)

    @property
    def context_boost(self) -> float:
        return self.config.context_boost

    def might_match(self, text: str) -> bool:
        """A quick check that lets the engine skip lines with nothing in them."""
        return self._compiled.search(text) is not None

    def score_match(self, value: str) -> float | None:
        """Return a score for a matched value, or None to reject it."""
        return self.BASE_SCORE

    def analyze(
        self,
        text: str,
        entities: list[str],
        nlp_artifacts: NlpArtifacts | None = None,
        regex_flags: int | None = None,
    ) -> list[RecognizerResult]:
        results = []
        for match in self._compiled.finditer(text):
            score = self.score_match(match.group())
            if score is not None:
                results.append(
                    RecognizerResult(
                        entity_type=self.ENTITY.value,
                        start=match.start(),
                        end=match.end(),
                        score=score,
                    )
                )
        return results

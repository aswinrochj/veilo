"""Raise or lower a score using the words near a match.

Presidio's own enhancer matches substrings, so "pan" matches "company" and "uid" matches "uuid".
It also only raises scores. This one compares whole words and can lower scores too.
"""

import re
from collections.abc import Iterable, Sequence
from functools import lru_cache

from presidio_analyzer import EntityRecognizer, RecognizerResult
from presidio_analyzer.context_aware_enhancers import ContextAwareEnhancer
from presidio_analyzer.nlp_engine import NlpArtifacts

from veilo.config import VeiloConfig

NEGATIVE_CONTEXT = (
    "order",
    "order_id",
    "txn",
    "transaction",
    "invoice",
    "ref",
    "timestamp",
    "epoch",
    "uuid",
    "version",
    "build",
)

# How far back to look. This keeps the cost fixed even on very long lines.
MAX_CONTEXT_CHARS = 200

# Splits customerPanNo, customer_pan_no and CUSTOMER-PAN-NO into the same three words.
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")


def split_words(text: str) -> list[str]:
    """Split code or prose into lowercase words. Digits and symbols are dropped."""
    return [word.lower() for word in _WORD.findall(text)]


def words_before(text: str, start: int, count: int) -> list[str]:
    """Return up to `count` words before `start`, on the same line."""
    line_start = text.rfind("\n", 0, start) + 1
    window = text[max(line_start, start - MAX_CONTEXT_CHARS) : start]
    return split_words(window)[-count:] if count else []


@lru_cache(maxsize=1024)
def _padded(phrase: str) -> str:
    return f" {' '.join(split_words(phrase))} "


def contains_phrase(words: Sequence[str], phrases: Iterable[str]) -> bool:
    """True if any phrase appears as whole, consecutive words."""
    joined = f" {' '.join(words)} "
    return any(_padded(phrase) in joined for phrase in phrases)


class VeiloContextEnhancer(ContextAwareEnhancer):
    """Presidio calls this once per text, after every recognizer has run."""

    def __init__(self, config: VeiloConfig) -> None:
        super().__init__(
            context_similarity_factor=config.context_boost,
            min_score_with_context_similarity=0.0,
            context_prefix_count=config.words_before,
            context_suffix_count=0,
        )
        self.config = config

    def enhance_using_context(
        self,
        text: str,
        raw_results: list[RecognizerResult],
        nlp_artifacts: NlpArtifacts,
        recognizers: list[EntityRecognizer],
        context: list[str] | None = None,
    ) -> list[RecognizerResult]:
        by_id = {recognizer.id: recognizer for recognizer in recognizers}
        for result in raw_results:
            recognizer = by_id[
                result.recognition_metadata[RecognizerResult.RECOGNIZER_IDENTIFIER_KEY]
            ]
            nearby = words_before(text, result.start, self.config.words_before)
            for extra in context or []:
                nearby += split_words(extra)
            score = result.score
            if contains_phrase(nearby, recognizer.context or ()):
                score += getattr(recognizer, "context_boost", self.config.context_boost)
            if contains_phrase(nearby, NEGATIVE_CONTEXT):
                score -= self.config.negative_penalty
            result.score = round(min(max(score, 0.0), 1.0), 4)
        return raw_results

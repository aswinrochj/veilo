"""Raise or lower a score using the words near a match.

Presidio's own enhancer matches substrings, so "pan" matches "company" and "uid" matches "uuid".
It also only raises scores. This one compares whole words, can lower scores too, and lets the
closest label decide.
"""

import re
from collections.abc import Iterable, Sequence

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
    "booking",
    "shipment",
    "part",
    "sku",
    "model",
    "serial",
)

# How far to look. This keeps the cost fixed even on very long lines.
MAX_CHARS_BEFORE = 200
MAX_CHARS_AFTER = 40
WORDS_AFTER = 3

# Splits customerPanNo, customer_pan_no and CUSTOMER-PAN-NO into the same three words.
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")
# People also write mobileno and ifsccode as one word.
_ENDING = re.compile(r"(?:no|nos|num|number|id|code|s)$")
# Another ID or number. A label in front of it describes that value, not ours.
_OTHER_VALUE = re.compile(r"\w*(?:\d{4}|\*\*)[\w*]*")
_NEXT_FIELD = re.compile(r"[=:]")


def split_words(text: str) -> list[str]:
    """Split code or prose into lowercase words. Digits and symbols are dropped."""
    return [word.lower() for word in _WORD.findall(text)]


def words_before(text: str, start: int, count: int) -> list[str]:
    """Up to `count` words before `start`, on the same line and after any other value."""
    line_start = text.rfind("\n", 0, start) + 1
    window = text[max(line_start, start - MAX_CHARS_BEFORE) : start]
    others = list(_OTHER_VALUE.finditer(window))
    if others:
        window = window[others[-1].end() :]
    return split_words(window)[-count:] if count else []


def words_after(text: str, end: int) -> list[str]:
    """The first words after a value, unless they introduce the next value ("98..., pan=...")."""
    window = text[end : end + MAX_CHARS_AFTER].partition("\n")[0]
    if _NEXT_FIELD.search(window) or _OTHER_VALUE.search(window):
        return []
    return split_words(window)[:WORDS_AFTER]


class Phrases:
    """A set of labels that can be searched for in a list of words."""

    def __init__(self, phrases: Iterable[str]) -> None:
        self._phrases = {tuple(split_words(phrase)) for phrase in phrases}
        self._longest = max(map(len, self._phrases), default=0)

    def distance(self, words: Sequence[str]) -> int | None:
        """How many words lie between the closest label and the end of the list."""
        for gap in range(len(words)):
            end = len(words) - gap
            for size in range(1, min(self._longest, end) + 1):
                found = tuple(words[end - size : end])
                if found in self._phrases or (
                    size == 1 and (_ENDING.sub("", found[0]),) in self._phrases
                ):
                    return gap
        return None


_NEGATIVE = Phrases(NEGATIVE_CONTEXT)
_FAR = 1_000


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
        self._labels: dict[str, Phrases] = {}

    def _change(self, words: Sequence[str], entity: str, boost: float) -> float | None:
        """The score change from the closest label, or None if there is no label at all."""
        ours = self._labels[entity].distance(words)
        negative = _NEGATIVE.distance(words)
        others = [p.distance(words) for name, p in self._labels.items() if name != entity]
        rival = min((d for d in others if d is not None), default=None)
        if ours is None and negative is None and rival is None:
            return None
        ours, negative, rival = (_FAR if d is None else d for d in (ours, negative, rival))
        if negative < min(ours, rival):
            return -self.config.negative_penalty
        return boost if ours <= rival and ours < _FAR else 0.0

    def enhance_using_context(
        self,
        text: str,
        raw_results: list[RecognizerResult],
        nlp_artifacts: NlpArtifacts,
        recognizers: list[EntityRecognizer],
        context: list[str] | None = None,
    ) -> list[RecognizerResult]:
        if not self._labels:
            self._labels = {r.supported_entities[0]: Phrases(r.context or ()) for r in recognizers}
        boosts = {
            r.supported_entities[0]: getattr(r, "context_boost", self.config.context_boost)
            for r in recognizers
        }
        extra = [word for label in context or [] for word in split_words(label)]
        for result in raw_results:
            entity = result.entity_type
            before = extra + words_before(text, result.start, self.config.words_before)
            change = self._change(before, entity, boosts[entity])
            if change is None:
                # Reversed, because the closest word comes first after a value.
                after = words_after(text, result.end)
                change = self._change(after[::-1], entity, boosts[entity]) or 0.0
            result.score = round(min(max(result.score + change, 0.0), 1.0), 4)
        return raw_results

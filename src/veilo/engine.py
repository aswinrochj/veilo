"""The detection engine: Presidio, set up with our recognizers and our context rules."""

import re
from collections.abc import Iterable, Iterator
from typing import Any

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpArtifacts, NlpEngine
from spacy.tokens import Doc
from spacy.vocab import Vocab

from veilo.config import VeiloConfig
from veilo.context import VeiloContextEnhancer
from veilo.models import Detection, Entity
from veilo.recognizers import build_recognizers
from veilo.tabular import Header

LANGUAGE = "en"
# Every ID we look for has a digit or an @, so other lines can be skipped at once.
_WORTH_CHECKING = re.compile(r"[0-9@]")


class NoNlpEngine(NlpEngine):
    """Does no language processing.

    Presidio runs a spaCy model on every text. Our recognizers use patterns, checksums and nearby
    words, so they never need it, and skipping it makes scanning much faster.
    """

    def __init__(self) -> None:
        self._no_tokens = Doc(Vocab())

    def load(self) -> None:
        return None

    def is_loaded(self) -> bool:
        return True

    def process_text(self, text: str, language: str) -> NlpArtifacts:
        return NlpArtifacts([], self._no_tokens, [], [], self, language)

    def process_batch(
        self,
        texts: Iterable[str],
        language: str,
        batch_size: int = 1,
        n_process: int = 1,
        **kwargs: Any,
    ) -> Iterator[tuple[str, NlpArtifacts]]:
        for text in texts:
            yield text, self.process_text(text, language)

    def is_stopword(self, word: str, language: str) -> bool:
        return False

    def is_punct(self, word: str, language: str) -> bool:
        return False

    def get_supported_entities(self) -> list[str]:
        return []

    def get_supported_languages(self) -> list[str]:
        return [LANGUAGE]


def resolve_overlaps(detections: Iterable[Detection]) -> list[Detection]:
    """Keep the best detection wherever several cover the same text.

    Highest score wins, then the longest match. The result is in reading order.
    """
    kept: list[Detection] = []
    for candidate in sorted(detections, key=lambda d: (-d.score, d.start - d.end, d.start)):
        if all(candidate.end <= other.start or candidate.start >= other.end for other in kept):
            kept.append(candidate)
    return sorted(kept, key=lambda d: d.start)


class VeiloEngine:
    """Finds Indian personal data in text."""

    def __init__(self, config: VeiloConfig | None = None) -> None:
        self.config = config or VeiloConfig()
        self._recognizers = build_recognizers(self.config)
        registry = RecognizerRegistry(recognizers=self._recognizers, supported_languages=[LANGUAGE])
        self._analyzer = AnalyzerEngine(
            registry=registry,
            nlp_engine=NoNlpEngine(),
            supported_languages=[LANGUAGE],
            context_aware_enhancer=VeiloContextEnhancer(self.config),
        )

    def detect(self, text: str, context: list[str] | None = None) -> list[Detection]:
        """Return every detection at or above the threshold, in reading order.

        `context` adds words that are not in the text itself, such as a database column name.
        """
        if not _WORTH_CHECKING.search(text) or not any(
            recognizer.might_match(text) for recognizer in self._recognizers
        ):
            return []
        results = self._analyzer.analyze(
            text=text, language=LANGUAGE, context=context, score_threshold=self.config.threshold
        )
        return resolve_overlaps(
            Detection(entity=Entity(r.entity_type), start=r.start, end=r.end, score=r.score)
            for r in results
        )

    def detect_line(self, line: str, header: Header | None = None) -> list[Detection]:
        """Detect in one line. In a CSV file, each cell gets its column name as context."""
        row = header.split(line) if header else None
        if row is None:
            return self.detect(line)
        return [
            d.model_copy(update={"start": d.start + start, "end": d.end + start})
            for name, start, end in row
            for d in self.detect(line[start:end], context=[name])
        ]

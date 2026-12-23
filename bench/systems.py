"""The systems being compared: Veilo and two stock Presidio setups."""

from collections.abc import Iterable

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpArtifacts, NlpEngine, NlpEngineProvider
from presidio_analyzer.predefined_recognizers import (
    InAadhaarRecognizer,
    InGstinRecognizer,
    InPanRecognizer,
)

from bench.samples import Span
from veilo.engine import VeiloEngine
from veilo.models import Entity

# Presidio has no Indian mobile entity, but its phone recognizer supports Indian numbers.
PRESIDIO_NAMES = {
    "PHONE_NUMBER": Entity.MOBILE,
    "IN_AADHAAR": Entity.AADHAAR,
    "IN_PAN": Entity.PAN,
    "IN_GSTIN": Entity.GSTIN,
}

Scored = tuple[Span, float]


def spacy_nlp() -> NlpEngine:
    """Presidio defaults to a large spaCy model. The small one is enough for ID patterns."""
    return NlpEngineProvider(
        nlp_configuration={
            "nlp_engine_name": "spacy",
            "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
        }
    ).create_engine()


def stock_presidio(nlp: NlpEngine, indian: bool) -> AnalyzerEngine:
    registry = RecognizerRegistry(supported_languages=["en"])
    registry.load_predefined_recognizers(languages=["en"], nlp_engine=nlp)
    if indian:
        for recognizer in (InAadhaarRecognizer(), InPanRecognizer(), InGstinRecognizer()):
            registry.add_recognizer(recognizer)
    return AnalyzerEngine(registry=registry, nlp_engine=nlp, supported_languages=["en"])


def supported(analyzer: AnalyzerEngine) -> list[Entity]:
    names = analyzer.get_supported_entities("en")
    return [entity for name, entity in PRESIDIO_NAMES.items() if name in names]


def run_presidio(
    analyzer: AnalyzerEngine, texts: Iterable[str], artifacts: Iterable[NlpArtifacts]
) -> list[list[Scored]]:
    """Run only the recognizers we can compare. Other entities, like PERSON, are not scored."""
    available = set(analyzer.get_supported_entities("en"))
    wanted = [name for name in PRESIDIO_NAMES if name in available]
    return [
        [
            (Span(start=r.start, end=r.end, entity=PRESIDIO_NAMES[r.entity_type]), r.score)
            for r in analyzer.analyze(text, "en", entities=wanted, nlp_artifacts=nlp)
        ]
        for text, nlp in zip(texts, artifacts, strict=True)
    ]


def run_veilo(engine: VeiloEngine, texts: Iterable[str]) -> list[list[Span]]:
    return [
        [Span(start=d.start, end=d.end, entity=d.entity) for d in engine.detect(text)]
        for text in texts
    ]


def at_least(scored: list[list[Scored]], threshold: float) -> list[list[Span]]:
    return [[span for span, score in row if score >= threshold] for row in scored]

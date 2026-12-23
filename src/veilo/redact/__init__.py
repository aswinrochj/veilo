"""Replace personal data in text by masking, hashing or faking it."""

import os
from collections.abc import Callable
from enum import StrEnum

from presidio_anonymizer import AnonymizerEngine
from presidio_anonymizer.entities import OperatorConfig, RecognizerResult

from veilo.engine import VeiloEngine
from veilo.models import Detection, Entity
from veilo.redact.fake import fake_value, is_fake
from veilo.redact.hash import hash_value
from veilo.redact.mask import mask
from veilo.tabular import Header

SALT_VARIABLE = "VEILO_SALT"
MAX_PASSES = 10


class RedactMode(StrEnum):
    MASK = "mask"
    HASH = "hash"
    FAKE = "fake"


class MissingSaltError(ValueError):
    def __init__(self) -> None:
        super().__init__(f"hash and fake need a secret. Set the {SALT_VARIABLE} variable.")


class Redactor:
    """Finds and replaces personal data. Running it again on its own output changes nothing."""

    def __init__(self, engine: VeiloEngine, mode: RedactMode, salt: str | None = None) -> None:
        self.engine = engine
        self.mode = mode
        self.salt = salt or os.environ.get(SALT_VARIABLE, "")
        if mode is not RedactMode.MASK and not self.salt:
            raise MissingSaltError
        self._anonymizer = AnonymizerEngine()  # type: ignore[no-untyped-call]
        self._operators = {
            entity.value: OperatorConfig("custom", {"lambda": self._replacer(entity)})
            for entity in Entity
        }

    def _replacer(self, entity: Entity) -> Callable[[str], str]:
        match self.mode:
            case RedactMode.MASK:
                return mask
            case RedactMode.HASH:
                return lambda value: hash_value(value, self.salt)
            case RedactMode.FAKE:
                return lambda value: fake_value(entity, value, self.salt)

    def _is_done(self, text: str, found: Detection) -> bool:
        """True for a fake made by an earlier run."""
        value = text[found.start : found.end]
        return self.mode is RedactMode.FAKE and any(is_fake(e, value, self.salt) for e in Entity)

    def redact(
        self, text: str, skip: frozenset[Entity] = frozenset(), header: Header | None = None
    ) -> tuple[str, int]:
        """Return the new text and how many values were replaced.

        Replacing one value can reveal another that it was overlapping, so repeat until nothing is
        left. That is also what makes a second run a no-op.
        """
        replaced = 0
        for _ in range(MAX_PASSES):
            found = [
                d
                for d in self.engine.detect_line(text, header)
                if d.entity not in skip and not self._is_done(text, d)
            ]
            if not found:
                break
            replaced += len(found)
            text = self._anonymizer.anonymize(
                text=text,
                analyzer_results=[
                    RecognizerResult(d.entity.value, d.start, d.end, d.score) for d in found
                ],
                operators=dict(self._operators),
                # Presidio would otherwise join two Aadhaars separated by a space into one value.
                merge_entities_with_spaces=False,
            ).text
        return text, replaced

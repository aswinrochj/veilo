"""PAN: 5 letters, 4 digits, 1 letter. The 4th letter is the holder type.

The formula for the last letter is not public, so only the structure can be checked.
"""

from stdnum.in_ import pan

from veilo.models import Entity
from veilo.recognizers.base import (
    NOT_AFTER_ALNUM,
    NOT_BEFORE_ALNUM,
    VeiloRecognizer,
    has_mixed_case,
    normalise,
)

HOLDER_TYPES = "PCHFATBLJG"


class PanRecognizer(VeiloRecognizer):
    ENTITY = Entity.PAN
    REGEX = NOT_AFTER_ALNUM + r"[A-Za-z]{5}\d{4}[A-Za-z]" + NOT_BEFORE_ALNUM
    BASE_SCORE = 0.5
    CONTEXT = ("pan", "pan card", "permanent account")

    def score_match(self, value: str) -> float | None:
        number = normalise(value)
        if has_mixed_case(value) or number[3] not in HOLDER_TYPES or not pan.is_valid(number):
            return None
        return self.BASE_SCORE

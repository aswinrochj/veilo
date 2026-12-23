"""IFSC bank branch code: 4 letters, a zero, then 6 letters or digits."""

from veilo.models import Entity
from veilo.recognizers.base import (
    NOT_AFTER_ALNUM,
    NOT_BEFORE_ALNUM,
    VeiloRecognizer,
    has_mixed_case,
)


class IfscRecognizer(VeiloRecognizer):
    ENTITY = Entity.IFSC
    REGEX = NOT_AFTER_ALNUM + r"[A-Za-z]{4}0[A-Za-z0-9]{6}" + NOT_BEFORE_ALNUM
    BASE_SCORE = 0.4
    CONTEXT = ("ifsc", "branch", "bank", "rtgs", "neft")

    def score_match(self, value: str) -> float | None:
        return None if has_mixed_case(value) else self.BASE_SCORE

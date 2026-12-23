"""Aadhaar: 12 digits, where the last is a Verhoeff check digit."""

from stdnum.in_ import aadhaar

from veilo.models import Entity
from veilo.recognizers.base import NOT_AFTER_ALNUM, NOT_BEFORE_ALNUM, VeiloRecognizer, normalise


class AadhaarRecognizer(VeiloRecognizer):
    ENTITY = Entity.AADHAAR
    # The extra lookarounds stop a match inside a 16-digit card number (4-4-4-4).
    REGEX = (
        r"(?<!\d[ -])" + NOT_AFTER_ALNUM + r"[2-9]\d{3}([ -]?)\d{4}\1\d{4}"
        r"(?![ -]\d)" + NOT_BEFORE_ALNUM
    )
    BASE_SCORE = 0.4
    VALID_SCORE = 0.6
    CONTEXT = ("aadhaar", "aadhar", "uid", "uidai")

    def score_match(self, value: str) -> float | None:
        return self.VALID_SCORE if aadhaar.is_valid(normalise(value)) else None

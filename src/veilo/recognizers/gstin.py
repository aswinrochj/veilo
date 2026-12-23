"""GSTIN: state code + PAN + entity character + Z + a Luhn mod 36 check character."""

from stdnum import luhn
from stdnum.in_ import gstin, pan

from veilo.models import Entity
from veilo.recognizers.base import (
    NOT_AFTER_ALNUM,
    NOT_BEFORE_ALNUM,
    VeiloRecognizer,
    has_mixed_case,
    normalise,
)

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
# Ladakh and "Other Territory" are real codes that python-stdnum 2.2 rejects.
EXTRA_STATE_CODES = ("38", "97")


def is_valid_gstin(number: str) -> bool:
    if gstin.is_valid(number):
        return True
    return (
        number[:2] in EXTRA_STATE_CODES
        and pan.is_valid(number[2:12])
        and luhn.is_valid(number, ALPHABET)
    )


class GstinRecognizer(VeiloRecognizer):
    ENTITY = Entity.GSTIN
    REGEX = (
        NOT_AFTER_ALNUM
        + r"\d{2}[A-Za-z]{5}\d{4}[A-Za-z][1-9A-Za-z][Zz][0-9A-Za-z]"
        + NOT_BEFORE_ALNUM
    )
    BASE_SCORE = 0.6
    CONTEXT = ("gst", "gstin", "tax id")

    def score_match(self, value: str) -> float | None:
        if has_mixed_case(value) or not is_valid_gstin(normalise(value)):
            return None
        return self.BASE_SCORE

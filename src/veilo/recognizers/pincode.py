"""Pincode: 6 digits, not starting with 0. Any 6-digit number matches, so context is essential."""

from veilo.models import Entity
from veilo.recognizers.base import NOT_AFTER_ALNUM, NOT_BEFORE_ALNUM, VeiloRecognizer


class PincodeRecognizer(VeiloRecognizer):
    ENTITY = Entity.PINCODE
    REGEX = NOT_AFTER_ALNUM + r"[1-9]\d{2} ?\d{3}" + NOT_BEFORE_ALNUM
    BASE_SCORE = 0.1
    CONTEXT = ("pin", "pincode", "postal", "zip", "postcode")

    @property
    def context_boost(self) -> float:
        # The normal boost gives 0.1 + 0.35 = 0.45, which can never reach the 0.5 threshold.
        return self.config.pincode_context_boost

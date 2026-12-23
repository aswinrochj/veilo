"""UPI ID: name@psp. Unlike an email domain, the psp part has no dot."""

from veilo.models import Entity
from veilo.recognizers.base import VeiloRecognizer

KNOWN_PSPS = frozenset(
    ("okaxis", "okhdfcbank", "okicici", "oksbi", "ybl", "ibl", "axl", "paytm", "upi", "apl")
)


class UpiRecognizer(VeiloRecognizer):
    ENTITY = Entity.UPI
    # The final lookahead allows a full stop only if it ends a sentence (not "paytm.com").
    REGEX = (
        r"(?<![A-Za-z0-9._-])[A-Za-z0-9][A-Za-z0-9._-]{1,99}@[A-Za-z][A-Za-z0-9]{1,63}"
        r"(?![A-Za-z0-9_@-]|\.[A-Za-z0-9])"
    )
    BASE_SCORE = 0.3
    KNOWN_PSP_SCORE = 0.7
    CONTEXT = ("upi", "vpa", "gpay", "phonepe", "pay to")

    def score_match(self, value: str) -> float | None:
        psp = value.rpartition("@")[2].lower()
        return self.KNOWN_PSP_SCORE if psp in KNOWN_PSPS else self.BASE_SCORE

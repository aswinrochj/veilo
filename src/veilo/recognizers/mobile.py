"""Indian mobile number: 10 digits starting 6-9, with an optional +91, 91 or 0 prefix."""

from veilo.models import Entity
from veilo.recognizers.base import NOT_AFTER_ALNUM, NOT_BEFORE_ALNUM, VeiloRecognizer, normalise


class MobileRecognizer(VeiloRecognizer):
    ENTITY = Entity.MOBILE
    REGEX = NOT_AFTER_ALNUM + r"(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}" + NOT_BEFORE_ALNUM
    BASE_SCORE = 0.3
    CONTEXT = ("mobile", "phone", "contact", "whatsapp", "mob", "cell", "tel", "telephone", "ph")

    def score_match(self, value: str) -> float | None:
        number = normalise(value)[-10:]
        return None if len(set(number)) == 1 else self.BASE_SCORE

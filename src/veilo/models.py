"""Data types shared by the whole project."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class Entity(StrEnum):
    """The kinds of Indian personal data Veilo can find."""

    AADHAAR = "IN_AADHAAR"
    PAN = "IN_PAN"
    GSTIN = "IN_GSTIN"
    UPI = "IN_UPI"
    IFSC = "IN_IFSC"
    MOBILE = "IN_MOBILE"
    PINCODE = "IN_PINCODE"


class Level(StrEnum):
    """How serious a finding is. The names match SARIF levels."""

    ERROR = "error"
    WARNING = "warning"
    NOTE = "note"


ERROR_SCORE = 0.8
WARNING_SCORE = 0.5


def level_for(score: float) -> Level:
    if score >= ERROR_SCORE:
        return Level.ERROR
    if score >= WARNING_SCORE:
        return Level.WARNING
    return Level.NOTE


class Detection(BaseModel):
    """Where a value sits inside a piece of text. It never holds the value itself."""

    model_config = ConfigDict(frozen=True)

    entity: Entity
    start: int
    end: int
    score: float


class Finding(BaseModel):
    """A detection placed in a file, ready to report. Only the masked value is kept."""

    model_config = ConfigDict(frozen=True)

    entity: Entity
    score: float
    path: str
    line: int
    column: int
    end_column: int
    masked: str

    @property
    def level(self) -> Level:
        return level_for(self.score)

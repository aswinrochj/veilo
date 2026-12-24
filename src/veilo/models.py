"""Data types shared by the whole project."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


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


class RedactMode(StrEnum):
    """The ways to hide a value."""

    MASK = "mask"
    HASH = "hash"
    FAKE = "fake"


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


class ScanResult(BaseModel):
    """Everything one scan learned. Unreadable files are listed, so a failure is never silent."""

    findings: list[Finding] = Field(default_factory=list)
    suppressed: int = 0
    files_scanned: int = 0
    files_ignored: int = 0
    too_big: list[str] = Field(default_factory=list)  # also counted in files_ignored
    unreadable: list[str] = Field(default_factory=list)
    seconds: float = 0.0

    def add(self, other: "ScanResult") -> None:
        self.findings += other.findings
        self.suppressed += other.suppressed
        self.files_scanned += other.files_scanned
        self.files_ignored += other.files_ignored
        self.too_big += other.too_big
        self.unreadable += other.unreadable
        self.seconds += other.seconds


class ColumnReport(BaseModel):
    """What one database column seems to hold. Never contains a value from the database."""

    model_config = ConfigDict(frozen=True)

    table: str
    column: str
    sampled: int
    entity: Entity | None = None  # set when enough of the samples match
    shares: dict[Entity, float] = Field(default_factory=dict)  # every entity seen, even rarely

"""Settings that control scoring and scanning."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

CONFIG_FILE = ".veilo.toml"


class VeiloConfig(BaseModel):
    """All tunable numbers live here, so experiments never need code changes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    threshold: float = Field(default=0.5, ge=0, le=1)
    context_boost: float = Field(default=0.35, ge=0, le=1)
    pincode_context_boost: float = Field(default=0.45, ge=0, le=1)
    negative_penalty: float = Field(default=0.2, ge=0, le=1)
    words_before: int = Field(default=5, ge=0)
    max_file_bytes: int = Field(default=5 * 1024 * 1024, gt=0)


def load_config(folder: Path) -> VeiloConfig:
    """Read .veilo.toml from a folder, or use the defaults if there is none."""
    path = folder / CONFIG_FILE
    if not path.is_file():
        return VeiloConfig()
    return VeiloConfig(**tomllib.loads(path.read_text(encoding="utf-8")))

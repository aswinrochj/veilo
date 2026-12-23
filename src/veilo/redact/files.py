"""Redact whole files and folders."""

import os
import shutil
import tempfile
from pathlib import Path

from pydantic import BaseModel, Field

from veilo.redact import Redactor
from veilo.scanners.files import is_binary, walk
from veilo.suppress import inline_ignores


class RedactResult(BaseModel):
    replaced: int = 0
    files_changed: int = 0
    skipped: list[str] = Field(default_factory=list)


def redact_lines(redactor: Redactor, text: str) -> tuple[str, int]:
    """Redact line by line, exactly as the scanner reads, keeping every line ending."""
    parts, total = [], 0
    for line in text.split("\n"):
        new, count = redactor.redact(line, skip=inline_ignores(line))
        parts.append(new)
        total += count
    return "\n".join(parts), total


def _write_safely(target: Path, data: bytes, like: Path) -> None:
    """Write next to the target and then swap, so a crash cannot leave half a file."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent, prefix=".veilo-")
    try:
        with os.fdopen(handle, "wb") as file:
            file.write(data)
        shutil.copymode(like, name)
        Path(name).replace(target)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def redact_path(redactor: Redactor, source: Path, target: Path) -> RedactResult:
    """Redact source into target. They may be the same path.

    Files that cannot be handled are listed as skipped and are not copied, because an unredacted
    copy inside a "redacted" folder would be worse than a missing one.
    """
    result = RedactResult()
    for path in list(walk(source)) if source.is_dir() else [source]:
        relative = path.relative_to(source) if source.is_dir() else None
        name = relative.as_posix() if relative else path.name
        destination = target / relative if relative else target
        too_big = path.stat().st_size > redactor.engine.config.max_file_bytes
        if too_big or is_binary(path):
            result.skipped.append(name)
            continue
        try:
            text = path.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            result.skipped.append(name)
            continue
        new, count = redact_lines(redactor, text)
        result.replaced += count
        result.files_changed += bool(count)
        if count or destination != path:
            _write_safely(destination, new.encode("utf-8"), like=path)
    return result

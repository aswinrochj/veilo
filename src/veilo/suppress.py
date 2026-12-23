"""Let people mark findings they have checked: .veiloignore files and inline comments."""

import re
from collections.abc import Iterable
from pathlib import Path

from veilo.models import Entity

IGNORE_FILE = ".veiloignore"
_INLINE = re.compile(r"veilo:\s*ignore(?:\[([^\]]*)\])?", re.IGNORECASE)
_NAMES = {entity.value for entity in Entity}


def inline_ignores(line: str) -> frozenset[Entity]:
    """Entities to ignore on this line.

    `veilo: ignore` covers all of them, `veilo: ignore[IN_PAN]` only PAN. A misspelt name ignores
    nothing, so a typo shows the finding instead of hiding it.
    """
    match = _INLINE.search(line)
    if match is None:
        return frozenset()
    if match.group(1) is None:
        return frozenset(Entity)
    names = (name.strip().upper() for name in match.group(1).split(","))
    return frozenset(Entity(name) for name in names if name in _NAMES)


def _to_regex(pattern: str) -> re.Pattern[str]:
    """Translate a small, common part of .gitignore syntax: *, ?, **, leading / and trailing /."""
    folder_only = pattern.endswith("/")
    body = pattern.strip("/")
    anchored = "/" in body or pattern.startswith("/")
    out = "" if anchored else r"(?:.*/)?"
    i = 0
    while i < len(body):
        if body.startswith("**/", i):
            out += r"(?:.*/)?"
            i += 3
        elif body.startswith("**", i):
            out += ".*"
            i += 2
        else:
            out += {"*": "[^/]*", "?": "[^/]"}.get(body[i], re.escape(body[i]))
            i += 1
    return re.compile(out + (r"/.*" if folder_only else r"(?:/.*)?"))


class IgnoreRules:
    """The patterns of one .veiloignore file."""

    def __init__(self, lines: Iterable[str] = ()) -> None:
        stripped = (line.strip() for line in lines)
        self._patterns = [_to_regex(p) for p in stripped if p and not p.startswith("#")]

    @classmethod
    def load(cls, folder: Path) -> "IgnoreRules":
        path = folder / IGNORE_FILE
        return cls(path.read_text(encoding="utf-8").splitlines() if path.is_file() else ())

    def matches(self, relative_path: str) -> bool:
        return any(pattern.fullmatch(relative_path) for pattern in self._patterns)

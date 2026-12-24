"""Scan a file or a folder."""

import os
import time
from collections.abc import Iterator
from pathlib import Path

from veilo.engine import VeiloEngine
from veilo.models import ScanResult
from veilo.scanners.lines import scan_line
from veilo.scanners.logs import GZIP_SUFFIX, read_lines
from veilo.suppress import IgnoreRules
from veilo.tabular import CSV_SUFFIXES, Header

SKIP_FOLDERS = frozenset((".git", "node_modules", ".venv"))
SNIFF_BYTES = 8192


def is_binary(path: Path) -> bool:
    """Text files do not contain zero bytes. Git uses the same test."""
    with path.open("rb") as file:
        return b"\0" in file.read(SNIFF_BYTES)


def walk(root: Path) -> Iterator[Path]:
    """Every file under root, in a fixed order, without following links."""
    for folder, folders, names in os.walk(root):
        folders[:] = sorted(f for f in folders if f not in SKIP_FOLDERS)
        for name in sorted(names):
            path = Path(folder, name)
            if not path.is_symlink():
                yield path


def scan_path(engine: VeiloEngine, root: Path, base: Path | None = None) -> ScanResult:
    """Scan one file, or a whole folder.

    `base` is the folder that holds .veiloignore and that reported paths are relative to. It is
    normally the top of the repository. Without it, the scanned folder itself is used.
    """
    start = time.perf_counter()
    result = ScanResult()
    base = base or (root if root.is_dir() else root.parent)
    rules = IgnoreRules.load(base)
    for path in walk(root) if root.is_dir() else [root]:
        name = path.relative_to(base).as_posix()
        if rules.matches(name):
            result.files_ignored += 1
            continue
        try:
            compressed = path.suffix == GZIP_SUFFIX
            if is_binary(path) and not compressed:
                result.files_ignored += 1
                continue
            if path.stat().st_size > engine.config.max_file_bytes:
                result.too_big.append(name)
                result.files_ignored += 1
                continue
            header = None
            for number, line in read_lines(path):
                if number == 1 and path.suffix.lower() in CSV_SUFFIXES:
                    header = Header.read(line)
                findings, suppressed = scan_line(engine, line, name, number, header)
                result.findings += findings
                result.suppressed += suppressed
            result.files_scanned += 1
        except (OSError, EOFError):
            result.unreadable.append(name)
    result.seconds = time.perf_counter() - start
    return result

"""Scan only the lines a branch adds, so old leaks do not block a new pull request."""

import re
import subprocess
import time
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

from veilo.engine import VeiloEngine
from veilo.models import ScanResult
from veilo.scanners.lines import scan_line
from veilo.suppress import IgnoreRules

_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

AddedLine = tuple[str, int, str]


class GitError(RuntimeError):
    """Git could not produce the diff."""


def _git(repo: Path, *args: str) -> str:
    run = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=False)
    if run.returncode != 0:
        raise GitError(run.stderr.decode(errors="replace").strip() or "git failed")
    return run.stdout.decode("utf-8", errors="replace")


def _new_path(header: str) -> str:
    """Read the path from a `+++ b/some/file` line."""
    path = header.removeprefix("+++ ").removesuffix("\t")  # git adds a tab if there are spaces
    if path.startswith('"'):  # git quotes names that contain quotes, tabs or backslashes
        path = path[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
    return path.removeprefix("b/")


def added_lines(diff: Iterable[str]) -> Iterator[AddedLine]:
    """Yield (path, new line number, text) for each added line of a --unified=0 diff.

    The hunk header says how many lines follow, and we count them. Checking only the first
    characters would confuse an added line that itself starts with "++" with a file header.
    """
    path, number, removed, added = "", 0, 0, 0
    for line in diff:
        if removed and line.startswith("-"):
            removed -= 1
        elif added and line.startswith("+"):
            yield path, number, line[1:].removesuffix("\r")
            number += 1
            added -= 1
        elif line.startswith("+++ "):
            path = _new_path(line)
        elif match := _HUNK.match(line):
            removed = int(match[1] or 1)
            number = int(match[2])
            added = int(match[3] or 1)


def scan_diff(
    engine: VeiloEngine, repo: Path, base: str, head: str, only: Sequence[str] = ()
) -> ScanResult:
    """Scan what `head` adds since it split from `base`. `only` limits it to some paths."""
    start = time.perf_counter()
    # Turning names into commit IDs first means a name like "--output=x" cannot act as an option.
    commits = [
        _git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
        for ref in (base, head)
    ]
    diff = _git(
        repo,
        "-c",
        "core.quotepath=off",
        "diff",
        "--unified=0",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--find-renames",  # moving a file does not add its old lines again
        "--src-prefix=a/",
        "--dst-prefix=b/",
        "...".join(commits),
        "--",
        *only,
    )
    root = Path(_git(repo, "rev-parse", "--show-toplevel").removesuffix("\n"))
    rules = IgnoreRules.load(root)
    result = ScanResult()
    scanned: set[str] = set()
    ignored: set[str] = set()
    for path, number, line in added_lines(diff.split("\n")):
        if path in ignored or (path not in scanned and rules.matches(path)):
            ignored.add(path)
            continue
        scanned.add(path)
        findings, suppressed = scan_line(engine, line, path, number)
        result.findings += findings
        result.suppressed += suppressed
    result.files_scanned, result.files_ignored = len(scanned), len(ignored)
    result.seconds = time.perf_counter() - start
    return result

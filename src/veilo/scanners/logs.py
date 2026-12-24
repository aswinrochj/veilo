"""Scan log files of any size, plain or .gz, without loading them into memory."""

import gzip
import time
from collections import deque
from collections.abc import Iterable, Iterator
from concurrent.futures import Future, ProcessPoolExecutor
from itertools import batched
from multiprocessing import get_context
from pathlib import Path

from veilo.config import VeiloConfig
from veilo.engine import VeiloEngine
from veilo.models import Finding, ScanResult
from veilo.scanners.lines import scan_line

GZIP_SUFFIX = ".gz"
MAX_LINE_CHARS = 1_000_000  # a file with no line breaks must not fill the memory
BATCH_LINES = 2_000

NumberedLine = tuple[int, str]
BatchResult = tuple[list[Finding], int]


def read_lines(path: Path) -> Iterator[NumberedLine]:
    """Yield (line number, text) one at a time. Extremely long lines arrive in pieces."""
    opener = gzip.open if path.suffix == GZIP_SUFFIX else open
    with opener(path, "rt", encoding="utf-8", errors="replace", newline="\n") as file:
        number, new_line = 0, True
        while piece := file.readline(MAX_LINE_CHARS):
            number += new_line
            new_line = piece.endswith("\n")
            yield number, piece.rstrip("\r\n")


_worker_engine: VeiloEngine


def _start_worker(config: VeiloConfig) -> None:
    """Each process builds its engine once, not once per batch."""
    global _worker_engine
    _worker_engine = VeiloEngine(config)


def _scan_batch(engine: VeiloEngine, lines: tuple[NumberedLine, ...], name: str) -> BatchResult:
    findings: list[Finding] = []
    suppressed = 0
    for number, line in lines:
        found, hidden = scan_line(engine, line, name, number)
        findings += found
        suppressed += hidden
    return findings, suppressed


def _scan_in_worker(lines: tuple[NumberedLine, ...], name: str) -> BatchResult:
    return _scan_batch(_worker_engine, lines, name)


def _parallel(
    config: VeiloConfig, batches: Iterator[tuple[NumberedLine, ...]], name: str, workers: int
) -> Iterator[BatchResult]:
    """Scan in several processes, returning results in order.

    Only a few batches are queued at a time. Submitting everything at once would read the whole
    file into memory.
    """
    waiting: deque[Future[BatchResult]] = deque()
    with ProcessPoolExecutor(
        workers, mp_context=get_context("spawn"), initializer=_start_worker, initargs=(config,)
    ) as pool:
        for batch in batches:
            waiting.append(pool.submit(_scan_in_worker, batch, name))
            if len(waiting) >= workers * 2:
                yield waiting.popleft().result()
        while waiting:
            yield waiting.popleft().result()


def scan_log(
    engine: VeiloEngine, path: Path, workers: int = 1, name: str | None = None
) -> ScanResult:
    """Scan one log. `name` is how findings refer to it; the default is the file name."""
    start = time.perf_counter()
    name = name or path.name
    batches = batched(read_lines(path), BATCH_LINES)
    if workers > 1:
        outcomes = _parallel(engine.config, batches, name, workers)
    else:
        outcomes = (_scan_batch(engine, batch, name) for batch in batches)
    result = ScanResult(files_scanned=1)
    for findings, suppressed in outcomes:
        result.findings += findings
        result.suppressed += suppressed
    result.seconds = time.perf_counter() - start
    return result


def scan_stream(engine: VeiloEngine, lines: Iterable[str], name: str) -> ScanResult:
    """Scan lines as they arrive, for example from another program."""
    start = time.perf_counter()
    result = ScanResult(files_scanned=1)
    for number, line in enumerate(lines, start=1):
        findings, suppressed = scan_line(engine, line.rstrip("\r\n"), name, number)
        result.findings += findings
        result.suppressed += suppressed
    result.seconds = time.perf_counter() - start
    return result

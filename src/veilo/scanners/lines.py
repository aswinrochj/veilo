"""Scan one line. Every text scanner uses this, so they all behave the same way."""

from veilo.engine import VeiloEngine
from veilo.models import Finding
from veilo.redact.mask import mask
from veilo.suppress import inline_ignores
from veilo.tabular import Header


def scan_line(
    engine: VeiloEngine, line: str, path: str, number: int, header: Header | None = None
) -> tuple[list[Finding], int]:
    """Return the findings on a line and how many were suppressed by a comment."""
    detections = engine.detect_line(line, header)
    if not detections:
        return [], 0
    ignored = inline_ignores(line)
    findings = [
        Finding(
            entity=d.entity,
            score=d.score,
            path=path,
            line=number,
            column=d.start + 1,
            end_column=d.end + 1,
            masked=mask(line[d.start : d.end]),
        )
        for d in detections
        if d.entity not in ignored
    ]
    return findings, len(detections) - len(findings)

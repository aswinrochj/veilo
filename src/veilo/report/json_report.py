"""Findings as plain JSON."""

import json
from collections import Counter
from collections.abc import Sequence

from veilo import __version__
from veilo.models import ColumnReport, ScanResult


def to_json(result: ScanResult) -> str:
    counts = Counter(finding.entity.value for finding in result.findings)
    document = {
        "tool": "veilo",
        "version": __version__,
        "summary": {
            "findings": len(result.findings),
            "by_entity": dict(sorted(counts.items())),
            "suppressed": result.suppressed,
            "files_scanned": result.files_scanned,
            "files_ignored": result.files_ignored,
            "too_big": result.too_big,
            "unreadable": result.unreadable,
            "seconds": round(result.seconds, 3),
        },
        "findings": [
            {**finding.model_dump(mode="json"), "level": finding.level.value}
            for finding in result.findings
        ],
    }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def columns_to_json(columns: Sequence[ColumnReport]) -> str:
    document = {
        "tool": "veilo",
        "version": __version__,
        "columns": [column.model_dump(mode="json") for column in columns],
    }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"

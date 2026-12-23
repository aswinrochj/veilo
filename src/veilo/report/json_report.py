"""Findings as plain JSON."""

import json
from collections import Counter

from veilo import __version__
from veilo.models import ScanResult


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
            "unreadable": result.unreadable,
            "seconds": round(result.seconds, 3),
        },
        "findings": [
            {**finding.model_dump(mode="json"), "level": finding.level.value}
            for finding in result.findings
        ],
    }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"

"""Findings as SARIF 2.1.0, the format GitHub uses to show problems inside a pull request."""

import hashlib
import json
from typing import Any
from urllib.parse import quote

from veilo import __version__
from veilo.models import Entity, Finding, ScanResult

SCHEMA = (
    "https://docs.oasis-open.org/sarif/sarif/v2.1.0/errata01/os/schemas/sarif-schema-2.1.0.json"
)

NAMES = {
    Entity.AADHAAR: "Aadhaar number",
    Entity.PAN: "PAN",
    Entity.GSTIN: "GSTIN",
    Entity.UPI: "UPI ID",
    Entity.IFSC: "IFSC code",
    Entity.MOBILE: "Indian mobile number",
    Entity.PINCODE: "pincode",
}
RULE_ORDER = list(Entity)


def _rule(entity: Entity) -> dict[str, Any]:
    name = NAMES[entity]
    return {
        "id": entity.value,
        "name": entity.name.capitalize(),
        "shortDescription": {"text": f"Possible {name}"},
        "fullDescription": {"text": f"This looks like an Indian {name}, which is personal data."},
        "help": {
            "text": "Remove the value or use a synthetic one. If you have checked that it is not "
            f"personal data, add the comment: veilo: ignore[{entity.value}]"
        },
    }


def _fingerprint(finding: Finding) -> str:
    """Stays the same when lines move, so GitHub does not report an old finding as new."""
    parts = "\x1f".join((finding.path, finding.entity, finding.masked))
    return hashlib.sha256(parts.encode()).hexdigest()


def _result(finding: Finding) -> dict[str, Any]:
    return {
        "ruleId": finding.entity.value,
        "ruleIndex": RULE_ORDER.index(finding.entity),
        "level": finding.level.value,
        "message": {
            "text": f"Possible {NAMES[finding.entity]}: {finding.masked} "
            f"(score {finding.score:.2f})"
        },
        "locations": [
            {
                "physicalLocation": {
                    "artifactLocation": {"uri": quote(finding.path)},
                    "region": {
                        "startLine": finding.line,
                        "startColumn": finding.column,
                        "endColumn": finding.end_column,
                    },
                }
            }
        ],
        "partialFingerprints": {"veilo/v1": _fingerprint(finding)},
    }


def to_sarif(result: ScanResult) -> str:
    document = {
        "$schema": SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "Veilo",
                        "version": __version__,
                        "rules": [_rule(entity) for entity in RULE_ORDER],
                    }
                },
                "columnKind": "unicodeCodePoints",
                "results": [_result(finding) for finding in result.findings],
            }
        ],
    }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"

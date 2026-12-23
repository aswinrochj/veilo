"""Output for GitHub Actions: inline annotations and a job summary."""

import html
from collections import Counter

from veilo.models import Finding, ScanResult
from veilo.report.sarif import NAMES

MAX_ROWS = 50


def _escape(text: str) -> str:
    """Escape a value for a workflow command.

    A pull request chooses its own file names. Without this, a name containing a line break could
    smuggle in a command of its own.
    """
    for raw, safe in (("%", "%25"), ("\r", "%0D"), ("\n", "%0A"), (":", "%3A"), (",", "%2C")):
        text = text.replace(raw, safe)
    return text


def annotation(finding: Finding) -> str:
    message = f"Possible {NAMES[finding.entity]} {finding.masked} (score {finding.score:.2f})"
    return (
        f"::{finding.level.value} file={_escape(finding.path)},line={finding.line},"
        f"col={finding.column},endColumn={finding.end_column},title=Veilo::{_escape(message)}"
    )


def _cell(text: str) -> str:
    return html.escape(text).replace("|", "&#124;").replace("\n", " ").replace("`", "&#96;")


def to_summary(result: ScanResult) -> str:
    """A Markdown job summary."""
    counts = Counter(NAMES[f.entity] for f in result.findings)
    lines = ["## Veilo: Indian personal data scan", ""]
    if counts:
        lines += ["| Type | Findings |", "|---|---|"]
        lines += [f"| {name} | {count} |" for name, count in counts.most_common()]
        lines += ["", "| Level | Type | Place | Masked value |", "|---|---|---|---|"]
        for f in sorted(result.findings, key=lambda f: -f.score)[:MAX_ROWS]:
            place, masked = _cell(f"{f.path}:{f.line}"), _cell(f.masked)
            lines.append(
                f"| {f.level.value} | {NAMES[f.entity]} | {place} | <code>{masked}</code> |"
            )
        if len(result.findings) > MAX_ROWS:
            lines.append(f"\nShowing {MAX_ROWS} of {len(result.findings)}. The SARIF file has all.")
    else:
        lines.append("No Indian personal data found.")
    lines += [
        "",
        f"Files scanned: {result.files_scanned}. Files ignored: {result.files_ignored}. "
        f"Findings suppressed: {result.suppressed}.",
    ]
    if result.unreadable:
        lines.append(f"**Could not read {len(result.unreadable)} file(s).**")
    return "\n".join(lines) + "\n"

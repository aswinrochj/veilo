"""A data inventory as one HTML page: what personal data was found, and where."""

from collections import Counter
from collections.abc import Sequence
from datetime import datetime

from jinja2 import Environment, PackageLoader, StrictUndefined

from veilo import __version__
from veilo.models import ColumnReport, ScanResult
from veilo.report.sarif import NAMES

TOP_FILES = 10
MAX_FINDINGS = 500

# autoescape matters: file and column names come from the scanned project, not from us.
_templates = Environment(
    loader=PackageLoader("veilo.report"), autoescape=True, undefined=StrictUndefined
)


def to_html(result: ScanResult | None, columns: Sequence[ColumnReport] | None = None) -> str:
    scan = result or ScanResult()
    return _templates.get_template("inventory.html.j2").render(
        version=__version__,
        created=datetime.now().astimezone().strftime("%d %B %Y, %H:%M"),
        label=lambda entity: NAMES[entity][0].upper() + NAMES[entity][1:],
        scan=result,
        columns=columns,
        by_entity=Counter(f.entity for f in scan.findings).most_common(),
        by_file=Counter(f.path for f in scan.findings).most_common(TOP_FILES),
        file_count=len({f.path for f in scan.findings}),
        findings=sorted(scan.findings, key=lambda f: (-f.score, f.path, f.line))[:MAX_FINDINGS],
        personal_columns=sum(c.entity is not None for c in columns or ()),
    )

"""The `veilo` command.

Exit codes: 0 nothing to block, 1 findings at or above --fail-on, 2 something went wrong.
"""

import importlib
import os
import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Column, Table
from sqlalchemy.exc import SQLAlchemyError

from veilo.config import load_config
from veilo.engine import VeiloEngine
from veilo.models import ERROR_SCORE, WARNING_SCORE, ColumnReport, ScanResult
from veilo.redact import RedactMode, Redactor
from veilo.redact.files import redact_path
from veilo.report.github import annotation, to_summary
from veilo.report.html_report import to_html
from veilo.report.json_report import columns_to_json, to_json
from veilo.report.sarif import NAMES, to_sarif
from veilo.scanners import GitError, scan_database, scan_diff, scan_path

OK, FOUND, FAILED = 0, 1, 2

app = typer.Typer(
    help="Find, report and redact Indian personal data. Not legal advice.",
    no_args_is_help=True,
    pretty_exceptions_enable=False,  # its tracebacks can print variables, which may hold real data
)
out = Console()
err = Console(stderr=True)


class ReportFormat(StrEnum):
    TABLE = "table"
    JSON = "json"
    SARIF = "sarif"
    HTML = "html"


class FailOn(StrEnum):
    WARNING = "warning"
    ERROR = "error"
    NEVER = "never"


class InventoryFormat(StrEnum):
    TABLE = "table"
    JSON = "json"
    HTML = "html"


FAIL_SCORES = {FailOn.WARNING: WARNING_SCORE, FailOn.ERROR: ERROR_SCORE}


def fail(message: str) -> typer.Exit:
    err.print(f"[red]Error:[/red] {escape(message)}")
    return typer.Exit(FAILED)


def make_engine(threshold: float | None = None) -> VeiloEngine:
    try:
        config = load_config(Path.cwd())
    except ValueError as error:
        raise fail(f".veilo.toml is not valid: {error}") from None
    return VeiloEngine(
        config if threshold is None else config.model_copy(update={"threshold": threshold})
    )


def write(text: str, target: Path | None) -> None:
    if target is None:
        typer.echo(text, nl=False)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    err.print(f"Report written to {escape(str(target))}")


def scan_paths(engine: VeiloEngine, paths: list[Path]) -> ScanResult:
    """Scan each path, naming files relative to the current folder where possible."""
    here = Path.cwd().resolve()
    result = ScanResult()
    for path in paths:
        full = path.resolve()
        result.add(scan_path(engine, full, here if full.is_relative_to(here) else None))
    return result


def print_scan(result: ScanResult) -> None:
    if result.findings:
        table = Table("Level", "Type", Column("Place", overflow="fold"), "Masked value", "Score")
        for f in result.findings:
            colour = "red" if f.score >= ERROR_SCORE else "yellow"
            table.add_row(
                f"[{colour}]{f.level.value}[/{colour}]",
                NAMES[f.entity],
                escape(f"{f.path}:{f.line}"),
                escape(f.masked),
                f"{f.score:.2f}",
            )
        out.print(table)
    out.print(
        f"{len(result.findings)} findings in {result.files_scanned} files "
        f"({result.seconds:.2f} s). {result.suppressed} suppressed, "
        f"{result.files_ignored} files ignored."
    )


@app.command()
def scan(
    paths: Annotated[list[Path], typer.Argument(exists=True, help="Files or folders to scan.")],
    diff: Annotated[
        str | None, typer.Option(metavar="BASE...HEAD", help="Scan only lines added since BASE.")
    ] = None,
    report_format: Annotated[ReportFormat, typer.Option("--format")] = ReportFormat.TABLE,
    out_file: Annotated[Path | None, typer.Option("--out", help="Write to a file.")] = None,
    threshold: Annotated[float | None, typer.Option(min=0, max=1)] = None,
    fail_on: Annotated[
        FailOn, typer.Option(help="Lowest level that gives exit code 1.")
    ] = FailOn.ERROR,
    github: Annotated[
        bool, typer.Option("--github", help="Also write annotations and a job summary.")
    ] = False,
) -> None:
    """Scan files, or only the lines a branch adds."""
    engine = make_engine(threshold)
    if diff is None:
        result = scan_paths(engine, paths)
    else:
        base, separator, head = diff.partition("...")
        if not (base and separator and head):
            raise fail("--diff needs the form BASE...HEAD, for example main...HEAD")
        try:
            result = scan_diff(engine, Path.cwd(), base, head, [str(p) for p in paths])
        except GitError as error:
            raise fail(f"git: {error}") from None

    match report_format:
        case ReportFormat.TABLE:
            print_scan(result)
        case ReportFormat.JSON:
            write(to_json(result), out_file)
        case ReportFormat.SARIF:
            write(to_sarif(result), out_file)
        case ReportFormat.HTML:
            write(to_html(result), out_file)
    if github:
        for finding in result.findings:
            typer.echo(annotation(finding))
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with Path(summary).open("a", encoding="utf-8") as file:
                file.write(to_summary(result))

    if fail_on is FailOn.NEVER:
        return
    if any(f.score >= FAIL_SCORES[fail_on] for f in result.findings):
        raise typer.Exit(FOUND)
    if result.unreadable:
        raise fail(f"could not read: {', '.join(result.unreadable)}")


def print_columns(columns: list[ColumnReport]) -> None:
    table = Table("Column", "Holds", "Rows sampled", "Share of rows that match")
    for c in columns:
        table.add_row(
            escape(f"{c.table}.{c.column}"),
            NAMES[c.entity] if c.entity else ("a few values" if c.shares else ""),
            str(c.sampled),
            ", ".join(f"{NAMES[e]} {share:.0%}" for e, share in c.shares.items()),
        )
    out.print(table)


@app.command()
def inventory(
    db_url: Annotated[
        str,
        typer.Option(
            envvar="VEILO_DB_URL", help="SQLAlchemy URL. Prefer the variable if it has a password."
        ),
    ],
    path: Annotated[
        Path | None, typer.Option(exists=True, help="Also scan these files (HTML only).")
    ] = None,
    report_format: Annotated[InventoryFormat, typer.Option("--format")] = InventoryFormat.TABLE,
    out_file: Annotated[Path | None, typer.Option("--out", help="Write to a file.")] = None,
) -> None:
    """Show which database columns hold personal data."""
    engine = make_engine()
    try:
        columns = scan_database(engine, db_url)
    except (SQLAlchemyError, ImportError) as error:
        # The full message can contain the URL with its password.
        raise fail(f"could not read the database ({type(error).__name__})") from None
    match report_format:
        case InventoryFormat.TABLE:
            print_columns(columns)
        case InventoryFormat.JSON:
            write(columns_to_json(columns), out_file)
        case InventoryFormat.HTML:
            write(to_html(scan_paths(engine, [path]) if path else None, columns), out_file)


@app.command()
def redact(
    path: Annotated[Path, typer.Argument(exists=True)],
    mode: Annotated[RedactMode, typer.Option()],
    out_path: Annotated[
        Path | None, typer.Option("--out", help="Write a redacted copy here.")
    ] = None,
    in_place: Annotated[
        bool, typer.Option("--in-place", help="Change the original files.")
    ] = False,
) -> None:
    """Replace personal data. Needs --out or --in-place, so originals never change by accident."""
    if (out_path is None) == (not in_place):
        raise fail("choose either --out or --in-place")
    try:
        redactor = Redactor(make_engine(), mode)
    except ValueError as error:
        raise fail(str(error)) from None
    if out_path is not None and out_path.exists():
        raise fail(f"{out_path} already exists")
    result = redact_path(redactor, path, out_path or path)
    out.print(f"Replaced {result.replaced} values in {result.files_changed} files.")
    if result.skipped:
        raise fail(f"not redacted (binary, too big or not UTF-8): {', '.join(result.skipped)}")


@app.command()
def bench(
    data: Annotated[Path, typer.Option(exists=True)] = Path("bench/v1"),
    report: Annotated[Path, typer.Option()] = Path("out/bench.md"),
) -> None:
    """Run the benchmark. Works only inside a copy of the Veilo repository."""
    if not Path("bench/evaluate.py").is_file():
        raise fail("run this from the top folder of the Veilo repository")
    sys.path.insert(0, str(Path.cwd()))
    importlib.import_module("bench.evaluate").main(["--data", str(data), "--report", str(report)])


def main() -> None:
    """Turn a crash into exit code 2, so it is never confused with "findings" (1)."""
    try:
        app()
    except Exception as error:
        if os.environ.get("VEILO_DEBUG"):
            raise
        # Only the type: an error message could contain a piece of the scanned text.
        err.print(f"[red]Internal error:[/red] {type(error).__name__}. Set VEILO_DEBUG=1 for more.")
        sys.exit(FAILED)

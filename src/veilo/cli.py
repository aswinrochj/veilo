"""The `veilo` command.

Exit codes: 0 nothing to block, 1 findings at or above --fail-on, 2 something went wrong.

Slow libraries are imported inside the commands that need them, so `veilo` and `veilo --help`
answer quickly.
"""

import importlib
import io
import os
import random
import shutil
import sys
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Column, Table

from veilo import __version__
from veilo.config import CONFIG_FILE, VeiloConfig, load_config
from veilo.intro import intro
from veilo.models import ERROR_SCORE, WARNING_SCORE, ColumnReport, RedactMode, ScanResult
from veilo.report.github import annotation, to_summary
from veilo.report.json_report import columns_to_json, to_json
from veilo.report.sarif import NAMES, to_sarif

if TYPE_CHECKING:
    from veilo.engine import VeiloEngine

OK, FOUND, FAILED = 0, 1, 2
FIND, FIX, SETUP = "Find", "Hide", "Set up and learn"
STDIN = Path("-")

app = typer.Typer(
    help="Find, report and redact Indian personal data. Not legal advice.",
    epilog="Exit codes: 0 nothing to block, 1 findings that block, 2 something went wrong.",
    context_settings={"help_option_names": ["-h", "--help"]},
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

OutFile = Annotated[Path | None, typer.Option("--out", "-o", help="Write the report to a file.")]
Threshold = Annotated[
    float | None, typer.Option("--threshold", "-t", min=0, max=1, help="Lowest score to report.")
]
FailOnOption = Annotated[FailOn, typer.Option(help="Lowest level that gives exit code 1.")]
Quiet = Annotated[bool, typer.Option("--quiet", "-q", help="Print no table, only set the code.")]


def show_version(wanted: bool) -> None:
    if wanted:
        typer.echo(f"veilo {__version__}")
        raise typer.Exit


@app.callback(invoke_without_command=True)
def start(
    context: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "--version", "-V", callback=show_version, is_eager=True, help="Show the version."
        ),
    ] = False,
) -> None:
    if context.invoked_subcommand is None:
        out.print(intro(), highlight=False)


def fail(message: str) -> typer.Exit:
    err.print(f"[red]Error:[/red] {escape(message)}")
    return typer.Exit(FAILED)


def read_config() -> VeiloConfig:
    try:
        return load_config(Path.cwd())
    except ValueError as error:
        raise fail(f"{CONFIG_FILE} is not valid: {error}") from None


def make_engine(threshold: float | None = None) -> "VeiloEngine":
    from veilo.engine import VeiloEngine

    config = read_config()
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


def choose_format[F: StrEnum](kinds: type[F], chosen: F | None, out_file: Path | None) -> F:
    """Without --format, take it from the file name: report.html means HTML."""
    if out_file is None:
        return chosen or kinds("table")
    if chosen is None:
        ending = out_file.suffix.lstrip(".").lower()
        if ending not in [kind.value for kind in kinds]:
            raise fail(f"add --format, because {out_file.name} does not say which one you want")
        chosen = kinds(ending)
    if chosen.value == "table":
        raise fail("a table cannot be written to a file. Use --format json or html")
    return chosen


def display_name(path: Path) -> str:
    """The path from the current folder, or just the file name if it is somewhere else."""
    full, here = path.resolve(), Path.cwd().resolve()
    return full.relative_to(here).as_posix() if full.is_relative_to(here) else full.name


def scan_paths(engine: "VeiloEngine", paths: list[Path]) -> ScanResult:
    """Scan each path, naming files relative to the current folder where possible."""
    from veilo.scanners import scan_path, scan_stream

    here = Path.cwd().resolve()
    result = ScanResult()
    for path in paths:
        if path == STDIN:
            text = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="replace")
            result.add(scan_stream(engine, text, "stdin"))
            continue
        full = path.resolve()
        result.add(scan_path(engine, full, here if full.is_relative_to(here) else None))
    return result


def plural(count: int, word: str) -> str:
    return f"{count} {word}" + ("" if count == 1 else "s")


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
        f"{plural(len(result.findings), 'finding')} in {plural(result.files_scanned, 'file')} "
        f"({result.seconds:.2f} s). {result.suppressed} suppressed, "
        f"{result.files_ignored} files ignored."
    )


def report(result: ScanResult, chosen: ReportFormat, out_file: Path | None, quiet: bool) -> None:
    match chosen:
        case ReportFormat.TABLE:
            if not quiet:
                print_scan(result)
        case ReportFormat.JSON:
            write(to_json(result), out_file)
        case ReportFormat.SARIF:
            write(to_sarif(result), out_file)
        case ReportFormat.HTML:
            from veilo.report.html_report import to_html

            write(to_html(result), out_file)


def finish(result: ScanResult, fail_on: FailOn) -> None:
    """Warn about anything that was not checked, then set the exit code."""
    if result.too_big:
        err.print(
            f"[yellow]Not checked, too big:[/yellow] {escape(', '.join(result.too_big))}. "
            "Use: veilo logs FILE"
        )
    if fail_on is FailOn.NEVER:
        return
    if any(f.score >= FAIL_SCORES[fail_on] for f in result.findings):
        raise typer.Exit(FOUND)
    if result.unreadable:
        raise fail(f"could not read: {', '.join(result.unreadable)}")


@app.command(
    rich_help_panel=FIND,
    epilog="Try `veilo scan .`, `veilo scan . --diff main...HEAD` or `cat a.log | veilo scan -`",
)
def scan(
    paths: Annotated[
        list[Path],
        typer.Argument(
            exists=True, allow_dash=True, help="Files or folders. Use - to read piped text."
        ),
    ],
    diff: Annotated[
        str | None, typer.Option(metavar="BASE...HEAD", help="Scan only lines added since BASE.")
    ] = None,
    report_format: Annotated[
        ReportFormat | None,
        typer.Option("--format", "-f", help="Default: table, or the ending of --out."),
    ] = None,
    out_file: OutFile = None,
    threshold: Threshold = None,
    fail_on: FailOnOption = FailOn.ERROR,
    quiet: Quiet = False,
    github: Annotated[
        bool, typer.Option("--github", help="Also write annotations and a job summary.")
    ] = False,
) -> None:
    """Scan files, or only the lines a branch adds."""
    from veilo.scanners import GitError, scan_diff

    chosen = choose_format(ReportFormat, report_format, out_file)
    engine = make_engine(threshold)
    if diff is None:
        with err.status("Scanning..."):
            result = scan_paths(engine, paths)
    else:
        base, separator, head = diff.partition("...")
        if not (base and separator and head):
            raise fail("--diff needs the form BASE...HEAD, for example main...HEAD")
        if STDIN in paths:
            raise fail("--diff cannot be used with piped text")
        try:
            result = scan_diff(engine, Path.cwd(), base, head, [str(p) for p in paths])
        except GitError as error:
            raise fail(f"git: {error}") from None

    report(result, chosen, out_file, quiet)
    if github:
        for finding in result.findings:
            typer.echo(annotation(finding))
        if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
            with Path(summary).open("a", encoding="utf-8") as file:
                file.write(to_summary(result))
    finish(result, fail_on)


@app.command(rich_help_panel=FIND, epilog="Example: veilo logs app.log old.log.gz --workers 4")
def logs(
    files: Annotated[list[Path], typer.Argument(exists=True, dir_okay=False, help="Log files.")],
    workers: Annotated[
        int, typer.Option("--workers", "-w", min=1, help="Processes. Helps on very large files.")
    ] = 1,
    report_format: Annotated[
        ReportFormat | None,
        typer.Option("--format", "-f", help="Default: table, or the ending of --out."),
    ] = None,
    out_file: OutFile = None,
    threshold: Threshold = None,
    fail_on: FailOnOption = FailOn.ERROR,
    quiet: Quiet = False,
) -> None:
    """Scan log files of any size, plain or .gz, without filling the memory."""
    from veilo.scanners import scan_log

    chosen = choose_format(ReportFormat, report_format, out_file)
    engine = make_engine(threshold)
    result = ScanResult()
    with err.status("Scanning..."):
        for path in files:
            name = display_name(path)
            try:
                result.add(scan_log(engine, path, workers, name))
            except (OSError, EOFError):
                result.unreadable.append(name)
    report(result, chosen, out_file, quiet)
    finish(result, fail_on)


def print_columns(columns: list[ColumnReport]) -> None:
    # fold: a long name continues on the next line. Cutting it would hide which column it is.
    table = Table(Column("Column", overflow="fold"), "Holds", "Rows", "Matching rows")
    for c in columns:
        table.add_row(
            escape(f"{c.table}.{c.column}"),
            NAMES[c.entity] if c.entity else ("a few values" if c.shares else ""),
            str(c.sampled),
            ", ".join(f"{NAMES[e]} {share:.0%}" for e, share in c.shares.items()),
        )
    out.print(table)


@app.command(
    rich_help_panel=FIND, epilog="Example: veilo inventory --db-url sqlite:///app.db -o report.html"
)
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
    report_format: Annotated[
        InventoryFormat | None,
        typer.Option("--format", "-f", help="Default: table, or the ending of --out."),
    ] = None,
    out_file: OutFile = None,
) -> None:
    """Show which database columns hold personal data."""
    from sqlalchemy.exc import SQLAlchemyError

    from veilo.scanners import scan_database

    chosen = choose_format(InventoryFormat, report_format, out_file)
    engine = make_engine()
    try:
        columns = scan_database(engine, db_url)
    except (SQLAlchemyError, ImportError) as error:
        # The full message can contain the URL with its password.
        raise fail(f"could not read the database ({type(error).__name__})") from None
    match chosen:
        case InventoryFormat.TABLE:
            print_columns(columns)
        case InventoryFormat.JSON:
            write(columns_to_json(columns), out_file)
        case InventoryFormat.HTML:
            from veilo.report.html_report import to_html

            write(to_html(scan_paths(engine, [path]) if path else None, columns), out_file)


@app.command(rich_help_panel=FIX, epilog="Example: veilo redact data --mode mask -o clean-data")
def redact(
    path: Annotated[Path, typer.Argument(exists=True)],
    mode: Annotated[
        RedactMode, typer.Option("--mode", "-m", help="hash and fake need VEILO_SALT.")
    ],
    out_path: Annotated[
        Path | None, typer.Option("--out", "-o", help="Write a redacted copy here.")
    ] = None,
    in_place: Annotated[
        bool, typer.Option("--in-place", help="Change the original files.")
    ] = False,
) -> None:
    """Replace personal data. Needs --out or --in-place, so originals never change by accident."""
    from veilo.redact import Redactor
    from veilo.redact.files import redact_path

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


@app.command(rich_help_panel=SETUP)
def demo() -> None:
    """See Veilo work on made-up data. Reads and writes no files."""
    from veilo import synthetic
    from veilo.engine import VeiloEngine
    from veilo.redact import Redactor
    from veilo.scanners import scan_stream

    rng = random.Random()
    lines = [
        f"aadhaar = {synthetic.aadhaar(rng)}",
        f"order_id = {synthetic.aadhaar(rng)}",
        f"pay to {synthetic.upi(rng)}",
        f"mobile = {synthetic.mobile(rng)}",
    ]
    engine = VeiloEngine()  # the default settings, so the explanation below is always true
    masker = Redactor(engine, RedactMode.MASK)
    out.print("Four lines of made-up data, after masking:\n")
    for number, line in enumerate(lines, start=1):
        out.print(f"  {number}  {escape(masker.redact(line)[0])}", highlight=False)
    out.print()
    print_scan(scan_stream(engine, lines, "demo"))
    out.print(
        "\nLine 2 also passes the Aadhaar checksum, but the word before it is order_id, so Veilo "
        "leaves it alone.\nNext, try your own files: [cyan]veilo scan .[/cyan]"
    )


@app.command(rich_help_panel=SETUP)
def types() -> None:
    """List what Veilo looks for, and which words help it."""
    from veilo.recognizers import ALL_RECOGNIZERS

    table = Table("Type", "Name for ignore comments", "Words that help")
    for recognizer in ALL_RECOGNIZERS:
        table.add_row(
            NAMES[recognizer.ENTITY], recognizer.ENTITY.value, ", ".join(recognizer.CONTEXT)
        )
    out.print(table)
    out.print(
        "To accept a value you have checked, add a comment to its line: "
        + escape("veilo: ignore[IN_PAN]")
    )


CONFIG_TEXT = """\
# Settings for Veilo. Delete a line to use its default.

# Lowest score to report, from 0 to 1. Try 0.55 if there are too many false alarms.
threshold = 0.5

# Files bigger than this are skipped by `veilo scan`. Use `veilo logs` for those.
max_file_bytes = 5242880
"""
IGNORE_TEXT = """\
# Files and folders Veilo should not scan, one pattern per line. For example:
# tests/fixtures/
# *.min.js
"""


@app.command(rich_help_panel=SETUP)
def init() -> None:
    """Create .veilo.toml and .veiloignore here. Existing files are not changed."""
    for name, text in ((CONFIG_FILE, CONFIG_TEXT), (".veiloignore", IGNORE_TEXT)):
        path = Path(name)
        if path.exists():
            out.print(f"Kept    {name} (already here)")
        else:
            path.write_text(text, encoding="utf-8")
            out.print(f"Created {name}")


@app.command(rich_help_panel=SETUP)
def doctor() -> None:
    """Check that Veilo is ready to use here."""
    from veilo import synthetic
    from veilo.redact import SALT_VARIABLE

    good, note = "[green]ok  [/green]", "[yellow]note[/yellow]"
    out.print(f"{good} Veilo {__version__}, Python {sys.version.split()[0]}")
    config = read_config()  # stops with an explanation if the file is broken
    where = CONFIG_FILE if Path(CONFIG_FILE).is_file() else "the defaults"
    out.print(f"{good} Settings: {where}, threshold {config.threshold}")
    number = synthetic.aadhaar(random.Random())
    if not make_engine().detect(f"aadhaar {number}"):
        raise fail("a test Aadhaar was not found. Check the threshold in your settings")
    out.print(f"{good} Detection finds a made-up Aadhaar")
    if shutil.which("git"):
        out.print(f"{good} git is installed, so --diff works")
    else:
        out.print(f"{note} git is not installed. Only --diff needs it")
    salt = os.environ.get(SALT_VARIABLE, "")
    if salt and salt != "change-me":
        out.print(f"{good} {SALT_VARIABLE} is set")
    else:
        out.print(
            f"{note} {SALT_VARIABLE} has no secret yet. Only redact --mode hash or fake needs it"
        )


@app.command(rich_help_panel=SETUP)
def serve(
    port: Annotated[int, typer.Option("--port", "-p", min=1, max=65535)] = 8000,
    host: Annotated[
        str, typer.Option(help="The API has no login. Keep the default unless you add one.")
    ] = "127.0.0.1",
) -> None:
    """Run the web API on this computer. Press Ctrl+C to stop."""
    import uvicorn

    out.print(f"Test page: http://{host}:{port}/docs")
    uvicorn.run("veilo.api.main:app", host=host, port=port)


@app.command(rich_help_panel=SETUP)
def bench(
    data: Annotated[Path, typer.Option(exists=True)] = Path("bench/v1"),
    report_file: Annotated[Path, typer.Option("--report")] = Path("out/bench.md"),
) -> None:
    """Run the benchmark. Works only inside a copy of the Veilo repository."""
    if not Path("bench/evaluate.py").is_file():
        raise fail("run this from the top folder of the Veilo repository")
    sys.path.insert(0, str(Path.cwd()))
    importlib.import_module("bench.evaluate").main(
        ["--data", str(data), "--report", str(report_file)]
    )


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

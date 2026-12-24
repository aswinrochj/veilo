import gzip
import io
import json

import pytest
from rich.console import Console
from typer.testing import CliRunner

from veilo import __version__, cli, synthetic
from veilo.config import VeiloConfig, load_config
from veilo.intro import START, intro

runner = CliRunner()


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(*args, **kwargs):
    return runner.invoke(cli.app, [str(a) for a in args], **kwargs)


def test_veilo_alone_shows_the_intro():
    result = run()
    assert result.exit_code == 0
    for expected in (__version__, "Finds Indian personal data", "veilo demo", "not legal advice"):
        assert expected in result.output


def test_the_intro_fits_a_normal_terminal():
    console = Console(width=80, record=True, file=io.StringIO())
    console.print(intro())
    lines = console.export_text().splitlines()
    assert len([line for line in lines if "veilo " in line]) == len(START)
    assert any("Make a copy with values hidden" in line for line in lines)


def test_the_intro_never_mixes_with_a_report(folder):
    (folder / "a.txt").write_text("hello\n")
    json.loads(run("scan", ".", "-f", "json").stdout)  # would fail if anything else was printed


@pytest.mark.parametrize("option", ["--version", "-V"])
def test_version(option):
    assert run(option).stdout == f"veilo {__version__}\n"


@pytest.mark.parametrize("option", ["--help", "-h"])
def test_help_lists_every_command(option):
    shown = run(option).output
    for command in ("scan", "logs", "inventory", "redact", "demo", "types", "init", "doctor"):
        assert command in shown


def test_piped_text(rng):
    value = synthetic.aadhaar(rng)
    result = run("scan", "-", input=f"hello\naadhaar {value}\n")
    assert result.exit_code == 1
    assert "stdin:2" in result.output
    assert value not in result.output
    assert run("scan", "-", input="hello\n").exit_code == 0
    assert run("scan", "-", "--diff", "a...b", input="").exit_code == 2


def test_quiet_only_sets_the_code(rng):
    result = run("scan", "-", "-q", input=f"aadhaar {synthetic.aadhaar(rng)}\n")
    assert (result.exit_code, result.output) == (1, "")


def test_format_comes_from_the_file_name(folder):
    (folder / "a.txt").write_text("hello\n")
    assert run("scan", "a.txt", "-o", "r.json").exit_code == 0
    assert json.loads((folder / "r.json").read_text())["tool"] == "veilo"
    assert run("scan", "a.txt", "-o", "r.html").exit_code == 0
    assert "<html" in (folder / "r.html").read_text()


@pytest.mark.parametrize("extra", [("-o", "report"), ("-o", "r.json", "-f", "table")])
def test_out_is_never_silently_ignored(folder, extra):
    (folder / "a.txt").write_text("hello\n")
    assert run("scan", "a.txt", *extra).exit_code == 2


def test_big_files_are_named_and_logs_can_read_them(folder, rng):
    line = f"aadhaar {synthetic.aadhaar(rng)}\n"
    (folder / ".veilo.toml").write_text("max_file_bytes = 100\n")
    (folder / "big.log").write_text(line + "x" * 200 + "\n")
    skipped = run("scan", ".")
    assert skipped.exit_code == 0
    assert "Not checked, too big: big.log" in skipped.output
    found = run("logs", "big.log")
    assert found.exit_code == 1
    assert "big.log:1" in found.output


def test_logs_with_gzip_workers_and_folders(folder, rng):
    (folder / "sub").mkdir()
    text = f"mobile={synthetic.mobile(rng)}\n" * 3
    (folder / "sub" / "a.log.gz").write_bytes(gzip.compress(text.encode()))
    result = run("logs", "sub/a.log.gz", "-w", "2", "-f", "json", "--fail-on", "warning")
    assert result.exit_code == 1
    assert [f["path"] for f in json.loads(result.stdout)["findings"]] == ["sub/a.log.gz"] * 3


def test_logs_reports_a_broken_file(folder):
    (folder / "bad.gz").write_bytes(b"broken")
    assert run("logs", "bad.gz").exit_code == 2


def test_demo_always_shows_the_same_story(folder):
    for _ in range(20):  # the numbers are random each time
        result = run("demo")
        assert result.exit_code == 0
        assert "3 findings" in result.output
        assert "demo:2" not in result.output
    assert list(folder.iterdir()) == []


def test_types():
    shown = run("types").output
    assert "IN_AADHAAR" in shown and "IN_PINCODE" in shown


def test_init_creates_valid_files_and_keeps_existing_ones(folder):
    (folder / ".veiloignore").write_text("mine/\n")
    result = run("init")
    assert "Created .veilo.toml" in result.output
    assert "Kept    .veiloignore" in result.output
    assert (folder / ".veiloignore").read_text() == "mine/\n"
    assert load_config(folder) == VeiloConfig()
    assert "Kept    .veilo.toml" in run("init").output


def test_doctor(folder, monkeypatch):
    monkeypatch.setenv("VEILO_SALT", "very-secret-value")
    result = run("doctor")
    assert result.exit_code == 0
    assert "VEILO_SALT is set" in result.output
    assert "very-secret-value" not in result.output
    monkeypatch.delenv("VEILO_SALT")
    assert "no secret yet" in run("doctor").output
    (folder / ".veilo.toml").write_text("wrong = 1\n")
    assert run("doctor").exit_code == 2


def test_serve_stays_on_this_computer_by_default(monkeypatch):
    calls = []
    monkeypatch.setattr("uvicorn.run", lambda app, **options: calls.append((app, options)))
    assert run("serve", "-p", "9000").exit_code == 0
    assert calls == [("veilo.api.main:app", {"host": "127.0.0.1", "port": 9000})]

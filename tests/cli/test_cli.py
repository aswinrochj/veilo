import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from rich.console import Console
from typer.testing import CliRunner

from bench import clinic
from veilo import cli, synthetic

DEMO = Path(__file__).parents[2] / "demo-repo"
runner = CliRunner()


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def run(*args):
    return runner.invoke(cli.app, [str(a) for a in args])


def test_exit_0_when_clean(folder):
    (folder / "a.txt").write_text("nothing here 42\n")
    assert run("scan", ".").exit_code == 0


@pytest.mark.parametrize(
    ("fail_on", "error_file", "warning_file"), [("error", 1, 0), ("warning", 1, 1), ("never", 0, 0)]
)
def test_fail_on(folder, rng, fail_on, error_file, warning_file):
    (folder / "error.txt").write_text(f"aadhaar {synthetic.aadhaar(rng)}\n")
    (folder / "warning.txt").write_text(f"mobile {synthetic.mobile(rng)}\n")
    assert run("scan", "error.txt", "--fail-on", fail_on).exit_code == error_file
    assert run("scan", "warning.txt", "--fail-on", fail_on).exit_code == warning_file


@pytest.mark.parametrize(
    "args",
    [
        ("scan", "missing.txt"),
        ("scan", ".", "--diff", "main"),
        ("scan", ".", "--diff", "main...HEAD"),  # not a git repository
        ("scan", ".", "--threshold", "2"),
        ("inventory", "--db-url", "nonsense"),
        ("redact", ".", "--mode", "mask"),
        ("bench", "--data", "."),
    ],
)
def test_exit_2_on_mistakes(folder, args):
    assert run(*args).exit_code == 2


def test_exit_2_when_a_file_cannot_be_read(folder):
    (folder / "bad.gz").write_bytes(b"broken")
    result = run("scan", ".")
    assert result.exit_code == 2
    assert "bad.gz" in result.output
    assert run("scan", ".", "--fail-on", "never").exit_code == 0


def test_bad_config_is_exit_2(folder):
    (folder / ".veilo.toml").write_text("treshold = 1\n")
    assert run("scan", ".").exit_code == 2


def test_crash_is_exit_2_and_hides_the_message(folder, monkeypatch, capsys):
    def crash(*_):
        raise RuntimeError("secret 234567890123")

    monkeypatch.setattr(cli, "scan_paths", crash)
    monkeypatch.setattr(sys, "argv", ["veilo", "scan", "."])
    with pytest.raises(SystemExit) as stop:
        cli.main()
    assert stop.value.code == 2
    shown = capsys.readouterr()
    assert "RuntimeError" in shown.err
    assert "234567890123" not in shown.err + shown.out


@pytest.mark.parametrize("report_format", ["table", "json", "sarif", "html"])
def test_no_format_shows_a_raw_value(folder, rng, report_format):
    value = synthetic.aadhaar(rng)
    (folder / "a.txt").write_text(f"aadhaar {value}\n")
    result = run("scan", ".", "--format", report_format)
    assert result.exit_code == 1
    assert value not in result.output
    assert value[-4:] in result.output


def test_paths_are_relative_to_the_current_folder(folder, rng):
    (folder / "src").mkdir()
    (folder / "src" / "a.txt").write_text(f"pan {synthetic.pan(rng)}\n")
    result = run("scan", "src", "--format", "json", "--out", "r/x.json")
    assert result.exit_code == 1
    assert json.loads((folder / "r/x.json").read_text())["findings"][0]["path"] == "src/a.txt"
    (folder / ".veiloignore").write_text("src/\n")
    assert run("scan", "src").exit_code == 0
    assert run("scan", "src/a.txt").exit_code == 0


def test_diff_and_path_filter(folder, rng):
    def git(*args):
        subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], check=True
        )

    git("init", "-q", "-b", "main")
    (folder / "a.txt").write_text(f"pan {synthetic.pan(rng)}\n")
    git("add", "-A")
    git("commit", "-q", "--no-gpg-sign", "-m", "old leak")
    git("checkout", "-q", "-b", "feature")
    (folder / "sub").mkdir()
    (folder / "sub" / "b.txt").write_text(f"pan {synthetic.pan(rng)}\n")
    git("add", "-A")
    git("commit", "-q", "--no-gpg-sign", "-m", "new leak")
    result = run("scan", ".", "--diff", "main...feature", "--format", "json")
    assert result.exit_code == 1
    assert [f["path"] for f in json.loads(result.stdout)["findings"]] == ["sub/b.txt"]
    assert run("scan", "a.txt", "--diff", "main...feature").exit_code == 0


def test_github_output(folder, rng, monkeypatch):
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(folder / "summary.md"))
    (folder / "a.py").write_text(f"pan = '{synthetic.pan(rng)}'\n")
    result = run("scan", "a.py", "--github", "--format", "sarif", "--out", "v.sarif")
    assert "::error file=a.py,line=1,col=8,endColumn=18,title=Veilo::Possible PAN" in result.stdout
    assert "| PAN | 1 |" in (folder / "summary.md").read_text()


def test_inventory(folder, rng):
    db = sqlite3.connect(folder / "a.db")
    db.execute("CREATE TABLE people (pan TEXT, note TEXT)")
    db.execute("INSERT INTO people VALUES (?, 'hi')", (synthetic.pan(rng),))
    db.commit()
    url = f"sqlite:///{folder / 'a.db'}"
    assert "people.pan" in run("inventory", "--db-url", url).output
    columns = json.loads(run("inventory", "--db-url", url, "--format", "json").stdout)["columns"]
    assert [c["entity"] for c in columns] == ["IN_PAN", None]
    page = run("inventory", "--db-url", url, "--format", "html", "--path", ".").stdout
    assert "people.pan" in page
    assert "Files scanned" in page


def test_inventory_never_cuts_a_column_name(folder, monkeypatch):
    monkeypatch.setattr(cli, "out", Console(width=80))
    clinic.build(folder / "c.db")
    shown = run("inventory", "--db-url", f"sqlite:///{folder / 'c.db'}").output
    assert "…" not in shown
    for table, column in clinic.TRUTH:
        assert f"{table}.{column}" in shown


def test_database_errors_do_not_show_the_password(folder):
    result = run("inventory", "--db-url", "postgresql+psycopg://u:hunter2@127.0.0.1:1/x")
    assert result.exit_code == 2
    assert "hunter2" not in result.output


def test_redact_copy_then_scan_is_clean(folder):
    shutil.copytree(DEMO, folder / "app")
    before = (folder / "app/app.py").read_text()
    result = run("redact", "app", "--mode", "mask", "--out", "clean")
    assert result.exit_code == 0, result.output
    assert "Replaced 3 values in 3 files" in result.output
    assert (folder / "app/app.py").read_text() == before
    assert run("scan", "clean").exit_code == 0
    assert run("redact", "app", "--mode", "mask", "--out", "clean").exit_code == 2  # exists


def test_redact_in_place_keeps_line_endings_and_mode(folder, rng):
    path = folder / "a.sh"
    path.write_bytes(f"pan {synthetic.pan(rng)}\r\nkeep {'x'}\r\n".encode())
    path.chmod(0o755)
    assert run("redact", "a.sh", "--mode", "mask", "--in-place").exit_code == 0
    data = path.read_bytes()
    assert data.count(b"\r\n") == 2 and data.startswith(b"pan ******")
    assert path.stat().st_mode & 0o777 == 0o755


def test_redact_needs_a_salt_and_lists_skipped_files(folder, rng, monkeypatch):
    monkeypatch.delenv("VEILO_SALT", raising=False)
    (folder / "a.txt").write_text(f"pan {synthetic.pan(rng)}\n")
    assert run("redact", "a.txt", "--mode", "hash", "--in-place").exit_code == 2
    (folder / "photo.bin").write_bytes(b"\0")
    result = run("redact", ".", "--mode", "mask", "--in-place")
    assert result.exit_code == 2
    assert "photo.bin" in result.output

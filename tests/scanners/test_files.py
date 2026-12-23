import gzip
from pathlib import Path

from veilo import synthetic
from veilo.models import Entity
from veilo.scanners import scan_path

DEMO = Path(__file__).parents[2] / "demo-repo"


def test_demo_repo_leaks_are_found_and_the_order_id_is_not(engine):
    result = scan_path(engine, DEMO)
    assert {(f.path, f.entity) for f in result.findings} == {
        ("app.py", Entity.AADHAAR),
        ("tests/fixtures/customer.json", Entity.PAN),
        ("config.yaml", Entity.UPI),
    }
    assert len(result.findings) == 3
    assert result.unreadable == []


def test_position_and_masking(engine, rng, tmp_path):
    value = synthetic.pan(rng)
    (tmp_path / "a.py").write_text(f"x = 1\npan = '{value}'\n")
    (finding,) = scan_path(engine, tmp_path).findings
    assert (finding.path, finding.line, finding.column, finding.end_column) == ("a.py", 2, 8, 18)
    assert finding.masked == "******" + value[-4:]
    assert value not in finding.model_dump_json()


def test_skips_folders_binaries_and_big_files(engine, rng, tmp_path):
    line = f"pan {synthetic.pan(rng)}\n"
    for name in (".git/a", "node_modules/a.js", ".venv/a.py", "ok/a.txt"):
        path = tmp_path / name
        path.parent.mkdir(parents=True)
        path.write_text(line)
    (tmp_path / "photo.bin").write_bytes(b"\0\1" + line.encode())
    (tmp_path / "big.txt").write_text(line + "x" * engine.config.max_file_bytes)
    result = scan_path(engine, tmp_path)
    assert [f.path for f in result.findings] == ["ok/a.txt"]
    assert (result.files_scanned, result.files_ignored) == (1, 2)


def test_suppression_is_counted(engine, rng, tmp_path):
    pan = synthetic.pan(rng)
    (tmp_path / "a.txt").write_text(
        f"pan {pan}  # veilo: ignore\npan {pan}  # veilo: ignore[IN_UPI]\n"
    )
    (tmp_path / "skip.log").write_text(f"pan {pan}\n")
    (tmp_path / ".veiloignore").write_text("*.log\n")
    result = scan_path(engine, tmp_path)
    assert [f.line for f in result.findings] == [2]
    assert (result.suppressed, result.files_ignored) == (1, 1)


def test_single_file_gzip_and_odd_bytes(engine, rng, tmp_path):
    line = f"pan {synthetic.pan(rng)}\n".encode()
    (tmp_path / "a.log.gz").write_bytes(gzip.compress(b"first\n" + line))
    (tmp_path / "latin.txt").write_bytes(b"caf\xe9 " + line)
    assert scan_path(engine, tmp_path / "a.log.gz").findings[0].line == 2
    assert len(scan_path(engine, tmp_path / "latin.txt").findings) == 1


def test_unreadable_files_are_reported(engine, tmp_path):
    (tmp_path / "broken.gz").write_bytes(b"not really gzip")
    assert scan_path(engine, tmp_path).unreadable == ["broken.gz"]


def test_links_are_not_followed(engine, rng, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text(f"pan {synthetic.pan(rng)}")
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "link.txt").symlink_to(outside)
    assert scan_path(engine, tmp_path / "repo").findings == []

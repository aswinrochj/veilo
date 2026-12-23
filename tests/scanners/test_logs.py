import gzip
import tracemalloc

from veilo import synthetic
from veilo.models import Entity
from veilo.scanners import logs, scan_log


def write_log(path, rng, lines, every=100):
    with path.open("w") as file:
        for n in range(lines):
            extra = f" mobile={synthetic.mobile(rng)}" if n % every == 0 else ""
            file.write(f"2026-03-04 10:22:31 INFO request {n} done{extra}\n")


def test_workers_give_the_same_answer_in_the_same_order(engine, rng, tmp_path):
    path = tmp_path / "app.log"
    write_log(path, rng, 5_000)
    one, two = scan_log(engine, path), scan_log(engine, path, workers=2)
    assert len(one.findings) == 50
    assert one.findings == two.findings
    assert one.findings[1].line == 101
    assert one.findings[0].entity is Entity.MOBILE


def test_gzip_matches_plain(engine, rng, tmp_path):
    path = tmp_path / "app.log"
    write_log(path, rng, 500)
    packed = tmp_path / "app.log.gz"
    packed.write_bytes(gzip.compress(path.read_bytes()))
    assert [f.line for f in scan_log(engine, packed).findings] == [
        f.line for f in scan_log(engine, path).findings
    ]


def test_reading_does_not_load_the_whole_file(tmp_path):
    path = tmp_path / "big.log"
    path.write_text("a line of about fifty characters, nothing in it...\n" * 400_000)
    tracemalloc.start()
    count = sum(1 for _ in logs.read_lines(path))
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert count == 400_000
    assert peak < 1_000_000 < path.stat().st_size


def test_very_long_line_keeps_its_number(monkeypatch, tmp_path):
    monkeypatch.setattr(logs, "MAX_LINE_CHARS", 10)
    path = tmp_path / "a.log"
    path.write_text("x" * 25 + "\nshort\n")
    assert [n for n, _ in logs.read_lines(path)] == [1, 1, 1, 2]

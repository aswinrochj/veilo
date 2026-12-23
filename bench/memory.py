"""Check that scanning a log ten times bigger does not use more memory.

python -m bench.memory
"""

import resource
import subprocess
import sys
import tempfile
from pathlib import Path

from bench.samples import load
from veilo.engine import VeiloEngine
from veilo.scanners import scan_log


def peak_mb(path: Path) -> float:
    """Scan in a fresh process and return its highest memory use."""
    run = subprocess.run(
        [sys.executable, "-m", "bench.memory", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(run.stdout)


def main() -> None:
    if len(sys.argv) > 1:
        scan_log(VeiloEngine(), Path(sys.argv[1]))
        print(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
        return
    # Clean lines only, so we measure the scanner and not the list of findings.
    lines = [s.text for s in load(Path("bench/v1/logs.jsonl")) if s.kind == "hard_negative"]
    with tempfile.TemporaryDirectory() as folder:
        for count in (20_000, 200_000):
            path = Path(folder) / f"{count}.log"
            with path.open("w", encoding="utf-8") as file:
                for index in range(count):
                    file.write(lines[index % len(lines)] + "\n")
            size = path.stat().st_size / 1e6
            print(f"{count:>7,} lines, {size:5.1f} MB file: peak memory {peak_mb(path):.0f} MB")


if __name__ == "__main__":
    main()

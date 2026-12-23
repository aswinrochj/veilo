"""Put synthetic personal data into real log lines from LogHub.

Uses three 2,000-line samples whose addresses are internal, so no real personal data is included.
python -m bench.inject_logs --seed 2026 --out bench/v1
"""

import argparse
import random
import urllib.request
from pathlib import Path

from bench.generate import LABELS, VALUES
from bench.samples import Sample, Span, save
from veilo.models import Entity

BASE_URL = "https://raw.githubusercontent.com/logpai/loghub/master"
SYSTEMS = ("HDFS", "Spark", "Zookeeper")
CACHE = Path("bench/.cache/loghub")


def fetch(url: str, path: Path) -> None:
    if not path.exists():
        with urllib.request.urlopen(url, timeout=30) as reply:
            path.write_bytes(reply.read())


def download(cache: Path = CACHE) -> dict[str, list[str]]:
    """Fetch the small sample files once and return their lines."""
    cache.mkdir(parents=True, exist_ok=True)
    fetch(f"{BASE_URL}/LICENSE", cache / "LICENSE")
    logs = {}
    for name in SYSTEMS:
        path = cache / f"{name}_2k.log"
        fetch(f"{BASE_URL}/{name}/{path.name}", path)
        logs[name] = path.read_text(encoding="utf-8").splitlines()
    return logs


def inject(rng: random.Random, line: str, entity: Entity) -> tuple[str, Span, bool]:
    """Add one value at a random gap between words. Four in five get a label."""
    value = VALUES[entity](rng)
    context = rng.random() < 0.8
    prefix = rng.choice(LABELS[entity]) + rng.choice(["=", ": ", " "]) if context else ""
    words = line.split(" ")
    gap = rng.randint(1, len(words))
    before = " ".join(words[:gap]) + " " + prefix
    after = " ".join(words[gap:])
    text = before + value + (" " + after if after else "")
    return text, Span(start=len(before), end=len(before) + len(value), entity=entity), context


def build(seed: int, logs: dict[str, list[str]], per_system: int = 500) -> list[Sample]:
    rng = random.Random(seed)
    samples = []
    for name, lines in logs.items():
        source = f"loghub/{name}"
        for index, line in enumerate(rng.sample(lines, per_system)):
            if index % 3 == 0:
                entity = rng.choice(list(Entity))
                text, span, context = inject(rng, line, entity)
                samples.append(
                    Sample(
                        text=text,
                        spans=[span],
                        kind="positive",
                        source=source,
                        category=entity.value,
                        context=context,
                    )
                )
            else:
                samples.append(
                    Sample(
                        text=line,
                        spans=[],
                        kind="hard_negative",
                        source=source,
                        category="plain_log_line",
                        context=False,
                    )
                )
    return samples


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    target = args.out / "logs.jsonl"
    if target.exists():
        parser.error(f"{target} is frozen. Choose a new folder.")
    samples = build(args.seed, download())
    save(target, samples)
    (args.out / "LOGHUB-LICENSE").write_bytes((CACHE / "LICENSE").read_bytes())
    print(f"Wrote {len(samples)} samples to {target}")


if __name__ == "__main__":
    main()

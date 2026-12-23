"""Measure Veilo against stock Presidio and write a report.

python -m bench.evaluate --data bench/v1 --report out/bench.md
"""

import argparse
import json
import platform
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any

from bench import clinic, metrics, systems
from bench.samples import Sample, load
from veilo.engine import VeiloEngine
from veilo.models import Entity
from veilo.scanners import scan_database, scan_log

VEILO = "Veilo"


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(line) + " |" for line in lines) + "\n"


def summarise(
    samples: list[Sample], predictions: list[list[Any]], supported: list[Entity]
) -> dict[str, Any]:
    result: dict[str, Any] = {"supported": [e.value for e in supported]}
    for name, match in (("exact", metrics.exact), ("overlap", metrics.overlap)):
        per_entity = metrics.score(samples, predictions, match)
        groups = {e.value: c for e, c in per_entity.items()}
        groups["all"] = metrics.total(per_entity)
        groups["supported_only"] = metrics.total(per_entity, supported)
        result[name] = {
            key: {
                "tp": c.tp,
                "fp": c.fp,
                "fn": c.fn,
                "precision": c.precision,
                "recall": c.recall,
                "f1": c.f1,
            }
            for key, c in groups.items()
        }
    result["hard_negatives"] = metrics.false_positive_rates(samples, predictions)
    result["recall_by_context"] = {
        entity.value: {"with": split[True].recall, "without": split[False].recall}
        for entity, split in metrics.recall_by_context(samples, predictions).items()
    }
    return result


def throughput(scan: Callable[[str], object], lines: Sequence[str]) -> dict[str, float]:
    size = sum(len(line.encode()) + 1 for line in lines)
    start = time.perf_counter()
    for line in lines:
        scan(line)
    seconds = time.perf_counter() - start
    return {
        "lines": len(lines),
        "lines_per_second": len(lines) / seconds,
        "mb_per_minute": size / 1e6 / seconds * 60,
    }


def log_file_speed(engine: VeiloEngine, lines: Sequence[str], workers: int) -> dict[str, float]:
    """Time the real log scanner on a real file: reading, detecting and masking."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "big.log"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        seconds = min(scan_log(engine, path, workers).seconds for _ in range(2))
        return {
            "lines": len(lines),
            "lines_per_second": len(lines) / seconds,
            "mb_per_minute": path.stat().st_size / 1e6 / seconds * 60,
        }


def database_columns(engine: VeiloEngine) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "clinic.db"
        clinic.build(path)
        reports = scan_database(engine, f"sqlite:///{path}")
    columns = [
        {
            "column": f"{r.table}.{r.column}",
            "truth": clinic.TRUTH[(r.table, r.column)],
            "predicted": r.entity,
        }
        for r in reports
    ]
    return {
        "columns": columns,
        "correct": sum(c["truth"] == c["predicted"] for c in columns),
        "total": len(columns),
    }


def git_commit() -> str:
    run = subprocess.run(
        ["git", "describe", "--always", "--dirty"], capture_output=True, text=True, check=False
    )
    return run.stdout.strip() or "unknown"


def evaluate(data: Path, speed_lines: int = 60_000) -> dict[str, Any]:
    samples = [s for path in sorted(data.glob("*.jsonl")) for s in load(path)]
    if not samples:
        raise FileNotFoundError(f"no .jsonl files in {data}")
    texts = [s.text for s in samples]
    log_lines = [s.text for s in samples if s.source.startswith("loghub/")] or texts

    engine = VeiloEngine()
    nlp = systems.spacy_nlp()
    artifacts = [a for _, a in nlp.process_batch(texts, "en", batch_size=128, n_process=4)]
    stock = systems.stock_presidio(nlp, indian=False)
    indian = systems.stock_presidio(nlp, indian=True)
    stock_scored = systems.run_presidio(stock, texts, artifacts)
    indian_scored = systems.run_presidio(indian, texts, artifacts)

    results = {VEILO: summarise(samples, systems.run_veilo(engine, samples), list(Entity))}
    for name, analyzer, scored in (
        ("Presidio stock", stock, stock_scored),
        ("Presidio + Indian", indian, indian_scored),
    ):
        # Presidio reports everything by default. Also show it with Veilo's threshold.
        for label, threshold in ((name, 0.0), (f"{name}, ≥{engine.config.threshold}", 0.5)):
            predictions = systems.at_least(scored, threshold)
            results[label] = summarise(samples, predictions, systems.supported(analyzer))

    repeated = (log_lines * (speed_lines // len(log_lines) + 1))[:speed_lines]
    few = repeated[: max(speed_lines // 120, 1)]  # Presidio is slow, so time it on fewer lines
    speed = {
        f"{VEILO}, 1 process": log_file_speed(engine, repeated, workers=1),
        f"{VEILO}, 4 processes": log_file_speed(engine, repeated, workers=4),
        "Presidio + Indian": throughput(lambda line: indian.analyze(line, "en"), few),
    }
    return {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": git_commit(),
        "data": str(data),
        "samples": len(samples),
        "positives": sum(s.kind == "positive" for s in samples),
        "python": platform.python_version(),
        "presidio": version("presidio-analyzer"),
        "config": engine.config.model_dump(),
        "systems": results,
        "database": database_columns(engine),
        "throughput": speed,
    }


def render(run: dict[str, Any]) -> str:
    all_systems = run["systems"]
    veilo = all_systems[VEILO]
    out = [
        "# Benchmark results\n",
        f"Data: `{run['data']}`, {run['samples']} samples ({run['positives']} positive). "
        f"Commit `{run['commit']}`, {run['time']}, Python {run['python']}, "
        f"Presidio {run['presidio']}.\n",
        "The data is synthetic, so these numbers do not predict accuracy on real systems.\n",
        "## All seven entities, exact match\n",
        table(
            ["System", "Precision", "Recall", "F1", "Hard negatives flagged"],
            [
                [
                    name,
                    *(pct(r["exact"]["all"][m]) for m in ("precision", "recall", "f1")),
                    pct(
                        sum(f for f, _ in r["hard_negatives"].values())
                        / max(sum(n for _, n in r["hard_negatives"].values()), 1)
                    ),
                ]
                for name, r in all_systems.items()
            ],
        ),
        "Presidio has no recognizer for some of these entities, which lowers its recall above. "
        "The next table is the fairer comparison.\n",
        "## F1 per entity, exact match\n",
        table(
            ["Entity", *all_systems],
            [
                [
                    entity,
                    *(
                        pct(r["exact"][entity]["f1"]) if entity in r["supported"] else "no support"
                        for r in all_systems.values()
                    ),
                ]
                for entity in veilo["supported"]
            ],
        ),
        "## Veilo per entity\n",
        table(
            [
                "Entity",
                "Precision",
                "Recall",
                "F1",
                "F1 (overlap)",
                "Recall with label",
                "Recall without label",
            ],
            [
                [
                    entity,
                    *(pct(veilo["exact"][entity][m]) for m in ("precision", "recall", "f1")),
                    pct(veilo["overlap"][entity]["f1"]),
                    pct(veilo["recall_by_context"][entity]["with"]),
                    pct(veilo["recall_by_context"][entity]["without"]),
                ]
                for entity in veilo["supported"]
            ],
        ),
        "## Hard negatives wrongly flagged\n",
        table(
            ["Category", *all_systems],
            [
                [
                    category,
                    *(
                        "{} / {}".format(*r["hard_negatives"][category])
                        for r in all_systems.values()
                    ),
                ]
                for category in veilo["hard_negatives"]
            ],
        ),
        "## Database columns, synthetic clinic\n",
        "{correct} of {total} columns classified correctly.\n".format(**run["database"]),
        table(
            ["Column classified wrongly", "Really holds", "Veilo says"],
            [
                [c["column"], c["truth"] or "nothing", c["predicted"] or "nothing"]
                for c in run["database"]["columns"]
                if c["truth"] != c["predicted"]
            ],
        )
        if run["database"]["correct"] < run["database"]["total"]
        else "",
        "## Speed on log lines\n",
        table(
            ["System", "Lines/second", "MB/minute", "Lines timed"],
            [
                [
                    name,
                    f"{s['lines_per_second']:,.0f}",
                    f"{s['mb_per_minute']:,.1f}",
                    f"{s['lines']:,}",
                ]
                for name, s in run["throughput"].items()
            ],
        ),
    ]
    return "\n".join(out)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("bench/v1"))
    parser.add_argument("--report", type=Path, default=Path("out/bench.md"))
    parser.add_argument("--speed-lines", type=int, default=60_000)
    args = parser.parse_args(argv)
    run = evaluate(args.data, args.speed_lines)
    runs = args.report.parent / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    stamp = run["time"].replace(":", "").replace("+0000", "Z")
    (runs / f"{stamp}.json").write_text(json.dumps(run, indent=2, ensure_ascii=False))
    args.report.write_text(render(run), encoding="utf-8")
    print(f"Wrote {args.report}")


if __name__ == "__main__":
    main()

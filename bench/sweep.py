"""Show how precision and recall change with the report threshold.

python -m bench.sweep --data bench/v1
"""

import argparse
from pathlib import Path

from bench import metrics
from bench.evaluate import pct, table
from bench.samples import Span, load
from veilo.config import VeiloConfig
from veilo.engine import VeiloEngine


def sweep(data: Path, thresholds: list[float]) -> str:
    samples = [s for path in sorted(data.glob("*.jsonl")) for s in load(path)]
    rows = []
    for threshold in thresholds:
        engine = VeiloEngine(VeiloConfig(threshold=threshold))
        predictions = [
            [Span(start=d.start, end=d.end, entity=d.entity) for d in engine.detect(s.text)]
            for s in samples
        ]
        overall = metrics.total(metrics.score(samples, predictions, metrics.exact))
        rates = metrics.false_positive_rates(samples, predictions).values()
        flagged = sum(f for f, _ in rates) / max(sum(n for _, n in rates), 1)
        rows.append(
            [
                f"{threshold:.2f}",
                pct(overall.precision),
                pct(overall.recall),
                pct(overall.f1),
                pct(flagged),
            ]
        )
    return table(["Threshold", "Precision", "Recall", "F1", "Hard negatives flagged"], rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("bench/v1"))
    print(sweep(parser.parse_args().data, [0.1, 0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.8]))

import json

import pytest

from bench import metrics
from bench.evaluate import main
from bench.generate import build
from bench.inject_logs import build as build_logs
from bench.samples import Sample, Span, load, save
from veilo.models import Entity

PAN, UPI = Entity.PAN, Entity.UPI


def span(start, end, entity=PAN):
    return Span(start=start, end=end, entity=entity)


def sample(spans, category="x", context=True):
    return Sample(
        text="x" * 50,
        spans=spans,
        kind="positive" if spans else "hard_negative",
        source="t",
        category=category,
        context=context,
    )


def test_counts_by_hand():
    truth = [span(0, 10), span(20, 30)]
    predicted = [span(0, 10), span(21, 30), span(40, 45, UPI)]
    exact = metrics.count(truth, predicted, metrics.exact)
    assert (exact[PAN].tp, exact[PAN].fp, exact[PAN].fn) == (1, 1, 1)
    assert (exact[UPI].tp, exact[UPI].fp, exact[UPI].fn) == (0, 1, 0)
    loose = metrics.count(truth, predicted, metrics.overlap)
    assert (loose[PAN].tp, loose[PAN].fp, loose[PAN].fn) == (2, 0, 0)


def test_one_prediction_cannot_match_twice():
    counts = metrics.count([span(0, 5), span(6, 10)], [span(0, 10)], metrics.overlap)
    assert (counts[PAN].tp, counts[PAN].fn) == (1, 1)


def test_precision_recall_f1():
    counts = metrics.Counts(tp=6, fp=2, fn=4)
    assert counts.precision == 0.75
    assert counts.recall == 0.6
    assert counts.f1 == pytest.approx(2 * 0.75 * 0.6 / (0.75 + 0.6))
    assert metrics.Counts().precision is None


def test_false_positive_rate_counts_samples_not_spans():
    samples = [sample([], "order"), sample([], "order"), sample([span(0, 5)])]
    predictions = [[span(0, 5), span(6, 9)], [], [span(0, 5)]]
    assert metrics.false_positive_rates(samples, predictions) == {"order": (1, 2)}


def test_generator_is_reproducible_and_spans_are_right():
    first = build(seed=5, per_source=2)
    assert first == build(seed=5, per_source=2)
    assert first != build(seed=6, per_source=2)
    for item in first:
        for s in item.spans:
            value = item.text[s.start : s.end]
            assert value == value.strip() and len(value) >= 6


def test_log_injection_keeps_the_original_words():
    lines = [f"INFO block blk_{n} done" for n in range(30)]
    for item in build_logs(1, {"HDFS": lines}, per_system=30):
        text = item.text
        for s in item.spans:
            text = text[: s.start] + text[s.end :]
        assert "INFO" in text and "done" in text


def test_kind_must_match_spans():
    with pytest.raises(ValueError, match="positives need spans"):
        Sample(text="a", spans=[], kind="positive", source="t", category="c", context=True)


def test_evaluate_writes_report_and_run(tmp_path):
    save(tmp_path / "data" / "small.jsonl", build(seed=5, per_source=2)[:40])
    assert len(load(tmp_path / "data" / "small.jsonl")) == 40
    report = tmp_path / "out" / "bench.md"
    main(["--data", str(tmp_path / "data"), "--report", str(report), "--speed-lines", "100"])
    assert "Presidio + Indian" in report.read_text()
    (run,) = (tmp_path / "out" / "runs").glob("*.json")
    assert json.loads(run.read_text())["samples"] == 40

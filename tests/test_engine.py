from pathlib import Path

import pytest
from pydantic import ValidationError

from bench.samples import load
from veilo import synthetic
from veilo.config import VeiloConfig, load_config
from veilo.engine import VeiloEngine, resolve_overlaps
from veilo.models import Detection, Entity, Level, level_for


def test_overlap_keeps_the_best_score():
    low = Detection(entity=Entity.MOBILE, start=0, end=12, score=0.5)
    high = Detection(entity=Entity.AADHAAR, start=0, end=12, score=0.6)
    after = Detection(entity=Entity.PAN, start=13, end=23, score=0.5)
    assert resolve_overlaps([after, low, high]) == [high, after]


def test_extra_context_raises_the_score(engine):
    assert engine.detect("9812345670") == []
    assert engine.detect("9812345670", context=["mobile_no"])[0].score == 0.65


def test_threshold_is_configurable(rng):
    text = f"value {synthetic.ifsc(rng)}"
    assert VeiloEngine(VeiloConfig(threshold=0.4)).detect(text)
    assert not VeiloEngine(VeiloConfig(threshold=0.41)).detect(text)


def test_several_values_come_back_in_order(engine, rng):
    text = f"pan {synthetic.pan(rng)}, upi {synthetic.upi(rng)}, mobile {synthetic.mobile(rng)}"
    assert [d.entity for d in engine.detect(text)] == [Entity.PAN, Entity.UPI, Entity.MOBILE]


@pytest.mark.parametrize(
    ("score", "level"),
    [(0.8, Level.ERROR), (0.79, Level.WARNING), (0.5, Level.WARNING), (0.49, Level.NOTE)],
)
def test_levels(score, level):
    assert level_for(score) is level


def test_config_file(tmp_path):
    assert load_config(tmp_path) == VeiloConfig()
    (tmp_path / ".veilo.toml").write_text("threshold = 0.7\n")
    assert load_config(tmp_path).threshold == 0.7
    (tmp_path / ".veilo.toml").write_text("treshold = 0.7\n")
    with pytest.raises(ValidationError):
        load_config(tmp_path)


def test_skipping_empty_lines_never_changes_the_result(engine):
    """The engine skips Presidio when no pattern matches. Compare with never skipping."""
    for sample in load(Path("bench/v1/logs.jsonl"))[:500]:
        full = engine._analyzer.analyze(sample.text, "en", score_threshold=0.5)
        assert bool(engine.detect(sample.text)) == bool(full)

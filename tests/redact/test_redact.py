import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from stdnum import verhoeff

from bench.generate import LABELS, VALUES
from veilo import synthetic
from veilo.engine import VeiloEngine
from veilo.models import Entity
from veilo.redact import MissingSaltError, RedactMode, Redactor
from veilo.redact.fake import fake_value, is_fake
from veilo.redact.hash import hash_value
from veilo.redact.mask import mask

SALT = "test-salt"
ENGINE = VeiloEngine()
REDACTORS = {mode: Redactor(ENGINE, mode, SALT) for mode in RedactMode}
seeds = st.integers(0, 2**32)


@st.composite
def messy_text(draw):
    """Several values with random labels and separators, often touching each other."""
    rng = random.Random(draw(seeds))
    parts = []
    for entity in draw(st.lists(st.sampled_from(list(Entity)), min_size=1, max_size=5)):
        parts.append(draw(st.sampled_from([*LABELS[entity], "", "order_id"])))
        parts.append(draw(st.sampled_from(["=", ": ", " ", "-", ""])))
        parts.append(VALUES[entity](rng))
        parts.append(draw(st.sampled_from([" ", ", ", "-", "\n", " 12 ", "", "."])))
    return "".join(parts)


@settings(max_examples=300, deadline=None)
@given(st.integers(10**10 * 2, 10**11 - 1))
def test_valid_aadhaar_with_a_label_is_always_found(body):
    number = str(body) + verhoeff.calc_check_digit(str(body))
    if number == number[::-1]:
        return  # Aadhaar numbers are never palindromes
    assert [d.entity for d in ENGINE.detect(f"aadhaar: {number}")] == [Entity.AADHAAR]


@pytest.mark.parametrize("mode", RedactMode)
@settings(max_examples=250, deadline=None)
@given(text=messy_text())
def test_redacting_twice_changes_nothing(mode, text):
    once, _ = REDACTORS[mode].redact(text)
    assert REDACTORS[mode].redact(once) == (once, 0)


@settings(max_examples=250, deadline=None)
@given(text=messy_text())
def test_masked_text_never_contains_a_found_value(text):
    masked, count = REDACTORS[RedactMode.MASK].redact(text)
    found = ENGINE.detect(text)
    assert count >= len(found)
    for d in found:
        assert text[d.start : d.end] not in masked


@settings(max_examples=200, deadline=None)
@given(st.text(max_size=40))
def test_mask_shows_at_most_four_characters(value):
    result = mask(value)
    assert len(result) == len(value)
    assert result[:-4] == "*" * len(value[:-4])
    if len(value) <= 4:
        assert set(result) <= {"*"}


@pytest.mark.parametrize("entity", Entity)
def test_fakes_are_valid_marked_and_repeatable(entity, rng):
    for _ in range(100):
        value = VALUES[entity](rng)
        fake = fake_value(entity, value, SALT)
        assert fake != value
        assert fake == fake_value(entity, value, SALT)
        assert is_fake(entity, fake, SALT)
        assert not is_fake(entity, fake, "another salt") or entity is Entity.PINCODE
        found = ENGINE.detect(f"{LABELS[entity][0]}: {fake}")
        assert [d.entity for d in found] == [entity]


@pytest.mark.parametrize(
    ("entity", "allowed"), [(Entity.AADHAAR, 2), (Entity.GSTIN, 0), (Entity.PAN, 0)]
)
def test_real_values_are_rarely_mistaken_for_fakes(entity, allowed):
    rng = random.Random(1)
    mistakes = sum(is_fake(entity, VALUES[entity](rng), SALT) for _ in range(5_000))
    assert mistakes <= allowed


def test_hash_ignores_formatting_and_depends_on_the_salt():
    assert hash_value("2345 6789 0123", SALT) == hash_value("234567890123", SALT)
    assert hash_value("234567890123", SALT) != hash_value("234567890123", "other")
    assert hash_value("x", SALT).startswith("veilo_h:")


def test_neighbouring_values_are_not_merged(rng):
    a, b = synthetic.pan(rng), synthetic.pan(rng)
    text, count = REDACTORS[RedactMode.MASK].redact(f"pan {a} {b}")
    assert (text, count) == (f"pan ******{a[-4:]} ******{b[-4:]}", 2)


@pytest.mark.parametrize("mode", [RedactMode.HASH, RedactMode.FAKE])
def test_salt_is_required(monkeypatch, mode):
    monkeypatch.delenv("VEILO_SALT", raising=False)
    with pytest.raises(MissingSaltError):
        Redactor(ENGINE, mode)
    monkeypatch.setenv("VEILO_SALT", "from-environment")
    assert Redactor(ENGINE, mode).salt == "from-environment"


def test_skip_leaves_an_entity_alone(rng):
    text = f"pan {synthetic.pan(rng)}"
    assert REDACTORS[RedactMode.MASK].redact(text, frozenset({Entity.PAN})) == (text, 0)

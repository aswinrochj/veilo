"""Every recognizer: valid, invalid checksum, hard negatives, with and without context."""

import random

import pytest
from stdnum.in_ import aadhaar as std_aadhaar
from stdnum.in_ import gstin as std_gstin
from stdnum.in_ import pan as std_pan

from veilo import synthetic
from veilo.models import Entity


def found(engine, text):
    return [(d.entity, text[d.start : d.end], d.score) for d in engine.detect(text)]


# entity, generator, context word, score with context, score without (None = below threshold)
CASES = [
    (Entity.AADHAAR, synthetic.aadhaar, "aadhaar", 0.95, 0.6),
    (Entity.PAN, synthetic.pan, "pan", 0.85, 0.5),
    (Entity.GSTIN, synthetic.gstin, "gstin", 0.95, 0.6),
    (Entity.UPI, synthetic.upi, "upi", 1.0, 0.7),
    (Entity.IFSC, synthetic.ifsc, "ifsc", 0.75, None),
    (Entity.MOBILE, synthetic.mobile, "mobile", 0.65, None),
    (Entity.PINCODE, synthetic.pincode, "pincode", 0.55, None),
]


@pytest.mark.parametrize(("entity", "make", "word", "with_context", "without"), CASES)
def test_valid_value_scores(engine, rng, entity, make, word, with_context, without):
    for _ in range(25):
        value = make(rng)
        assert found(engine, f"{word}: {value}") == [(entity, value, with_context)]
        expected = [] if without is None else [(entity, value, without)]
        assert found(engine, f"value {value} end") == expected


@pytest.mark.parametrize(
    ("entity", "make", "word"), [case[:3] for case in CASES if case[0] is not Entity.UPI]
)
def test_not_found_inside_a_longer_token(engine, rng, entity, make, word):
    assert entity not in [f[0] for f in found(engine, f"{word} {make(rng)}7x")]


def test_upi_longer_psp_is_a_different_unknown_psp(engine):
    # Any word is allowed as a psp, so this is one whole ID, not part of asha.k@ybl.
    assert found(engine, "upi asha.k@ybl7x") == [(Entity.UPI, "asha.k@ybl7x", 0.65)]
    assert found(engine, "upi asha.k@ybl_7x") == []


def test_generators_agree_with_stdnum(rng):
    for _ in range(200):
        assert std_aadhaar.is_valid(synthetic.aadhaar(rng))
        assert std_pan.is_valid(synthetic.pan(rng))
        gstin = synthetic.gstin(rng)
        assert std_gstin.is_valid(gstin) or gstin.startswith("38")


def wrong_check(value: str, rng: random.Random, alphabet: str) -> str:
    return value[:-1] + rng.choice([c for c in alphabet if c != value[-1]])


def test_aadhaar_wrong_check_digit_is_rejected(engine, rng):
    for _ in range(50):
        bad = wrong_check(synthetic.aadhaar(rng), rng, "0123456789")
        # A bad Aadhaar starting with 91 can still look like +91 and a mobile number.
        assert Entity.AADHAAR not in [f[0] for f in found(engine, f"aadhaar {bad}")]


@pytest.mark.parametrize("separator", [" ", "-"])
def test_aadhaar_grouping(engine, rng, separator):
    n = synthetic.aadhaar(rng)
    grouped = separator.join((n[:4], n[4:8], n[8:]))
    assert found(engine, f"Aadhaar no {grouped}") == [(Entity.AADHAAR, grouped, 0.95)]


def test_aadhaar_not_found_inside_card_number(engine, rng):
    n = synthetic.aadhaar(rng)
    assert found(engine, f"card {n[:4]} {n[4:8]} {n[8:]} 1111") == []


@pytest.mark.parametrize("word", ["order_id", "orderId", "txn", "invoice", "ref"])
def test_negative_context_hides_a_lucky_order_id(engine, rng, word):
    # The number passes Verhoeff by design: 0.6 - 0.2 = 0.4, below the threshold.
    assert found(engine, f"{word}={synthetic.aadhaar(rng)}") == []


def test_pan_needs_a_real_holder_type(engine):
    assert found(engine, "pan ABCXE1234F") == []
    assert found(engine, "pan ABCPE0000F") == []
    assert found(engine, "pan abcpe1234f") == [(Entity.PAN, "abcpe1234f", 0.85)]
    assert found(engine, "pan aBcPe1234f") == []


def test_gstin_wrong_check_character_is_rejected(engine, rng):
    for _ in range(50):
        bad = wrong_check(synthetic.gstin(rng), rng, "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        assert found(engine, f"gstin {bad}") == []


def test_gstin_accepts_ladakh(engine, rng):
    values = [synthetic.gstin(rng) for _ in range(500)]
    ladakh = [v for v in values if v.startswith("38")]
    assert ladakh
    for value in ladakh:
        assert found(engine, f"gstin {value}") == [(Entity.GSTIN, value, 0.95)]


@pytest.mark.parametrize("text", ["a.kumar@example.com", "help@paytm.com", "x@ybl.co.in"])
def test_email_is_not_upi(engine, text):
    assert found(engine, f"upi {text}") == []


def test_upi_unknown_psp_needs_context(engine):
    assert found(engine, "run as asha.k@newbank") == []
    assert found(engine, "vpa asha.k@newbank") == [(Entity.UPI, "asha.k@newbank", 0.65)]


def test_upi_may_end_a_sentence(engine):
    assert found(engine, "Pay to asha.k@ybl.") == [(Entity.UPI, "asha.k@ybl", 1.0)]


@pytest.mark.parametrize("prefix", ["+91 ", "+91-", "+91", "91", "0", ""])
def test_mobile_prefixes(engine, prefix):
    value = f"{prefix}9812345670"
    assert found(engine, f"phone {value}") == [(Entity.MOBILE, value, 0.65)]


@pytest.mark.parametrize("text", ["9999999999", "1734950000", "5812345670"])
def test_not_a_mobile(engine, text):
    assert found(engine, f"phone {text}") == []


def test_ifsc_fifth_character_must_be_zero(engine):
    assert found(engine, "ifsc ABCD1123456") == []


def test_pincode_cannot_start_with_zero(engine):
    assert found(engine, "pincode 012345") == []


def test_the_closest_label_decides(engine, rng):
    first, second = synthetic.aadhaar(rng), synthetic.aadhaar(rng)
    text = f"aadhaar {first}, order_id {second}"
    assert found(engine, text) == [(Entity.AADHAAR, first, 0.95)]
    assert found(engine, f"order for aadhaar {first}") == [(Entity.AADHAAR, first, 0.95)]
    assert found(engine, f"aadhaar order {first}") == []


def test_label_after_the_value(engine, rng):
    value = synthetic.mobile(rng)
    assert found(engine, f"{value} is my mobile") == [(Entity.MOBILE, value, 0.65)]
    assert found(engine, f"{value}, mobile=none") == []


def test_aadhaar_next_to_other_numbers(engine, rng):
    n = synthetic.aadhaar(rng)
    assert found(engine, f"aadhaar {n} 148 INFO") == [(Entity.AADHAAR, n, 0.95)]


def test_plus_91_is_never_an_aadhaar(engine, rng):
    for _ in range(200):
        assert found(engine, f"value +91{synthetic.mobile(rng)}") == []

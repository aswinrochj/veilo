import pytest

from veilo.context import contains_phrase, split_words, words_before


@pytest.mark.parametrize(
    "text", ["customerPanNo", "customer_pan_no", "CUSTOMER-PAN-NO", "customer pan no:"]
)
def test_split_words_handles_code_styles(text):
    assert split_words(text) == ["customer", "pan", "no"]


def test_context_uses_whole_words():
    assert not contains_phrase(split_words("company uuid spinner"), ["pan", "uid", "pin"])
    assert contains_phrase(split_words("order_id"), ["order_id"])
    assert contains_phrase(split_words("please pay to"), ["pay to"])
    assert not contains_phrase(split_words("pay it to"), ["pay to"])


def test_words_before_stays_on_the_line():
    text = "aadhaar\none two three X"
    assert words_before(text, text.index("X"), 5) == ["one", "two", "three"]
    assert words_before(text, text.index("X"), 2) == ["two", "three"]
    assert words_before(text, text.index("X"), 0) == []

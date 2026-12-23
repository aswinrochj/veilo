import pytest

from veilo.context import Phrases, split_words, words_after, words_before


@pytest.mark.parametrize(
    "text", ["customerPanNo", "customer_pan_no", "CUSTOMER-PAN-NO", "customer pan no:"]
)
def test_split_words_handles_code_styles(text):
    assert split_words(text) == ["customer", "pan", "no"]


def near(text, *phrases):
    return Phrases(phrases).distance(split_words(text))


def test_labels_match_whole_words_only():
    assert near("company uuid spinner", "pan", "uid", "pin") is None
    assert near("order_id", "order_id") == 0
    assert near("please pay to", "pay to") == 0
    assert near("pay it to", "pay to") is None
    assert near("pan of customer", "pan") == 2


@pytest.mark.parametrize("word", ["mobileno", "mobilenumber", "mobiles", "MOBILENO"])
def test_joined_endings(word):
    assert near(word, "mobile") == 0


def test_a_label_belongs_to_the_value_after_it():
    text = "order_id=88213 customer X"
    assert words_before(text, text.index("X"), 5) == ["customer"]
    text = "pan ******234F mobile X"
    assert words_before(text, text.index("X"), 5) == ["mobile"]


def test_words_after():
    assert words_after('X").mobile is not None', 1) == ["mobile", "is", "not"]
    assert words_after("X, pan=ABC", 1) == []
    assert words_after("X mobile 9812345670", 1) == []


def test_words_before_stays_on_the_line():
    text = "aadhaar\none two three X"
    assert words_before(text, text.index("X"), 5) == ["one", "two", "three"]
    assert words_before(text, text.index("X"), 2) == ["two", "three"]
    assert words_before(text, text.index("X"), 0) == []

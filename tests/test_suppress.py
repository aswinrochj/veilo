import pytest

from veilo.models import Entity
from veilo.suppress import IgnoreRules, inline_ignores


def test_inline_ignores():
    assert inline_ignores("x = 1") == frozenset()
    assert inline_ignores("x = 1  # veilo: ignore") == frozenset(Entity)
    assert inline_ignores("x  // veilo:ignore[IN_PAN]") == {Entity.PAN}
    assert inline_ignores("# veilo: ignore[IN_PAN, in_upi]") == {Entity.PAN, Entity.UPI}


def test_misspelt_entity_ignores_nothing():
    assert inline_ignores("# veilo: ignore[IN_PANN]") == frozenset()
    assert inline_ignores("# veilo: ignore[]") == frozenset()


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("*.log", "a.log", True),
        ("*.log", "deep/er/a.log", True),
        ("*.log", "a.log.txt", False),
        ("fixtures/", "tests/fixtures/a.json", True),
        ("fixtures/", "fixtures", False),
        ("/fixtures/", "tests/fixtures/a.json", False),
        ("tests/*.json", "tests/a.json", True),
        ("tests/*.json", "tests/deep/a.json", False),
        ("tests/**/*.json", "tests/a.json", True),
        ("tests/**/*.json", "tests/x/y/a.json", True),
        ("data", "data/a.csv", True),
        ("data", "database/a.csv", False),
        ("a?.txt", "ab.txt", True),
        ("# comment", "# comment", False),
        ("a+b.txt", "aab.txt", False),
    ],
)
def test_ignore_patterns(pattern, path, expected):
    assert IgnoreRules([pattern]).matches(path) is expected


def test_missing_ignore_file(tmp_path):
    assert not IgnoreRules.load(tmp_path).matches("anything")

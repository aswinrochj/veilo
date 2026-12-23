import pytest

from veilo import synthetic
from veilo.models import Entity
from veilo.redact import RedactMode, Redactor
from veilo.redact.files import redact_lines
from veilo.scanners import scan_path
from veilo.tabular import Header


@pytest.mark.parametrize(
    ("line", "names"),
    [
        ("name,mobile", ["name", "mobile"]),
        ("name\tmobile no", ["name", "mobile no"]),
        ('"name";"mobile"', ['"name"', '"mobile"']),
    ],
)
def test_header_is_recognised(line, names):
    header = Header.read(line)
    assert header is not None and header.names == names


@pytest.mark.parametrize("line", ["", "one", "Asha,9812345670", "a=1,b=2"])
def test_not_a_header(line):
    assert Header.read(line) is None


def test_quoted_delimiter_and_wrong_shape():
    header = Header.read("name,mobile")
    assert header.split('"Kumar, Asha",98') == [("name", 0, 13), ("mobile", 14, 16)]
    assert header.split("a,b,c") is None


def test_csv_file_uses_the_header(engine, rng, tmp_path):
    mobile, order = synthetic.mobile(rng), synthetic.aadhaar(rng)
    text = f"name,mobile,order_id\nAsha,{mobile},{order}\n"
    (tmp_path / "a.csv").write_text(text)
    (tmp_path / "a.txt").write_text(f"name,mobile,order_id\nAsha,{mobile},7\n")
    (finding,) = scan_path(engine, tmp_path).findings
    assert (finding.path, finding.entity, finding.line) == ("a.csv", Entity.MOBILE, 2)
    assert (finding.column, finding.end_column) == (6, 16)
    redacted, count = redact_lines(Redactor(engine, RedactMode.MASK), text, is_csv=True)
    assert count == 1
    assert mobile not in redacted and order in redacted

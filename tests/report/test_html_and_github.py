from veilo.models import ColumnReport, Entity, Finding, ScanResult
from veilo.report.github import annotation, to_summary
from veilo.report.html_report import to_html


def finding(path="a.py", score=0.9):
    return Finding(
        entity=Entity.PAN,
        score=score,
        path=path,
        line=3,
        column=1,
        end_column=11,
        masked="******234F",
    )


def test_html_shows_the_inventory():
    scan = ScanResult(findings=[finding(), finding("b.py")], suppressed=4, files_scanned=9)
    columns = [ColumnReport(table="t", column="c", sampled=5, entity=Entity.UPI, shares={})]
    page = to_html(scan, columns)
    for expected in ("a.py:3", "b.py", "******234F", "t.c", "UPI ID", "<dd>4</dd>", "not legal"):
        assert expected in page


def test_html_escapes_file_names():
    page = to_html(ScanResult(findings=[finding("<script>x</script>.py")]))
    assert "<script>" not in page


def test_html_for_a_clean_scan():
    assert "No personal data found" in to_html(ScanResult(files_scanned=1))


def test_annotation_cannot_be_injected():
    text = annotation(finding("a\n::set-output name=x::y,z.py"))
    assert "\n" not in text
    assert "file=a%0A%3A%3Aset-output name=x%3A%3Ay%2Cz.py," in text


def test_summary():
    summary = to_summary(ScanResult(findings=[finding("a|b.py")] * 60, unreadable=["x"]))
    assert "| PAN | 60 |" in summary
    assert "a&#124;b.py:3" in summary
    assert "Showing 50 of 60" in summary
    assert "Could not read 1" in summary
    assert "No Indian personal data" in to_summary(ScanResult())

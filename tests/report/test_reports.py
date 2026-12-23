import json
from pathlib import Path

import jsonschema
import pytest

from veilo import synthetic
from veilo.models import Entity, ScanResult
from veilo.report.json_report import to_json
from veilo.report.sarif import to_sarif
from veilo.scanners import scan_path

SCHEMA = json.loads((Path(__file__).parents[1] / "data" / "sarif-2.1.0.json").read_text())


@pytest.fixture
def scan(engine, rng, tmp_path):
    aadhaar, mobile = synthetic.aadhaar(rng), synthetic.mobile(rng)
    (tmp_path / "my notes.txt").write_text(f"aadhaar {aadhaar}\nmobile {mobile}\n")
    return scan_path(engine, tmp_path), [aadhaar, mobile]


def test_sarif_is_valid(scan):
    result, _ = scan
    document = json.loads(to_sarif(result))
    jsonschema.validate(document, SCHEMA)
    run = document["runs"][0]
    assert [r["level"] for r in run["results"]] == ["error", "warning"]
    assert {r["id"] for r in run["tool"]["driver"]["rules"]} == {e.value for e in Entity}
    for item in run["results"]:
        assert run["tool"]["driver"]["rules"][item["ruleIndex"]]["id"] == item["ruleId"]
    location = run["results"][1]["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "my%20notes.txt"
    assert location["region"]["startLine"] == 2


def test_empty_sarif_is_valid():
    jsonschema.validate(json.loads(to_sarif(ScanResult())), SCHEMA)


def test_schema_really_checks_something():
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({"version": "2.1.0"}, SCHEMA)


@pytest.mark.parametrize("report", [to_json, to_sarif])
def test_reports_never_contain_a_raw_value(scan, report):
    result, values = scan
    for value in values:
        assert value not in report(result)


def test_json_summary(scan):
    document = json.loads(to_json(scan[0]))
    assert document["summary"]["by_entity"] == {"IN_AADHAAR": 1, "IN_MOBILE": 1}
    assert document["findings"][0]["level"] == "error"

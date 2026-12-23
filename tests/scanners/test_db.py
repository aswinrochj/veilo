import os
import sqlite3

import pytest
from sqlalchemy import create_engine, text

from bench import clinic
from veilo import synthetic
from veilo.models import Entity
from veilo.scanners import scan_database
from veilo.scanners.db import SAMPLE_ROWS, classify_column


@pytest.fixture(scope="module")
def reports(engine, tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "clinic.db"
    clinic.build(path)
    return {(r.table, r.column): r for r in scan_database(engine, f"sqlite:///{path}")}


def test_every_text_column_is_reported(reports):
    assert set(reports) == set(clinic.TRUTH)


@pytest.mark.parametrize(
    ("column", "entity"),
    [
        (("patients", "aadhaar_no"), Entity.AADHAAR),
        (("patients", "pincode"), Entity.PINCODE),
        (("billing", "payer_pan"), Entity.PAN),
        (("patients", "ref_no"), None),
        (("patients", "full_name"), None),
    ],
)
def test_classification(reports, column, entity):
    assert reports[column].entity is entity


def test_free_text_below_the_limit_is_still_mentioned(reports):
    notes = reports[("patients", "notes")]
    assert notes.entity is None
    assert 0 < notes.shares[Entity.MOBILE] < 0.3


def test_sample_size_and_nulls(reports):
    assert reports[("patients", "full_name")].sampled == SAMPLE_ROWS
    assert reports[("patients", "mobile")].sampled < SAMPLE_ROWS


def test_thirty_percent_is_enough(engine, rng):
    values = [synthetic.pan(rng) for _ in range(3)] + ["none"] * 7
    assert classify_column(engine, "t", "c", values).entity is Entity.PAN
    assert classify_column(engine, "t", "c", [*values, "none"]).entity is None
    assert classify_column(engine, "t", "c", []).entity is None


def test_shape_alone_needs_nearly_every_value(engine, rng):
    mobiles = [synthetic.mobile(rng) for _ in range(20)]
    assert classify_column(engine, "t", "alt_no", mobiles).entity is Entity.MOBILE
    assert classify_column(engine, "t", "alt_no", mobiles[:19]).entity is None
    assert classify_column(engine, "t", "alt_no", [*mobiles, "x", "y"]).entity is None
    assert classify_column(engine, "t", "ref_no", mobiles).entity is None
    pins = [synthetic.pincode(rng) for _ in range(50)]
    assert classify_column(engine, "t", "amount", pins).entity is None


def test_odd_table_names(engine, rng, tmp_path):
    db = sqlite3.connect(tmp_path / "a.db")
    db.execute('CREATE TABLE "order; drop" ("pan no" TEXT, n INTEGER)')
    db.execute('INSERT INTO "order; drop" VALUES (?, 1)', (synthetic.pan(rng),))
    db.commit()
    (report,) = scan_database(engine, f"sqlite:///{tmp_path / 'a.db'}")
    assert (report.table, report.column, report.entity) == ("order; drop", "pan no", Entity.PAN)


@pytest.mark.skipif("VEILO_TEST_PG_URL" not in os.environ, reason="needs a PostgreSQL server")
def test_postgresql(engine, rng):
    url = os.environ["VEILO_TEST_PG_URL"]
    db = create_engine(url)
    with db.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS veilo_test"))
        connection.execute(text("CREATE TABLE veilo_test (upi_id varchar(80), note text, n int)"))
        connection.execute(
            text("INSERT INTO veilo_test VALUES (:upi, 'hello', 1)"), {"upi": synthetic.upi(rng)}
        )
    found = {r.column: r.entity for r in scan_database(engine, url) if r.table == "veilo_test"}
    with db.begin() as connection:
        connection.execute(text("DROP TABLE veilo_test"))
    db.dispose()
    assert found == {"upi_id": Entity.UPI, "note": None}

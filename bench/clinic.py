"""A synthetic clinic database for testing column classification."""

import random
import sqlite3
from pathlib import Path

from faker import Faker

from bench.generate import VALUES
from veilo import synthetic
from veilo.models import Entity

ROWS = 300

# What each text column really holds. None means no ID in at least 30% of its rows.
TRUTH: dict[tuple[str, str], Entity | None] = {
    ("patients", "full_name"): None,
    ("patients", "aadhaar_no"): Entity.AADHAAR,
    ("patients", "id_proof"): Entity.AADHAAR,  # vague name
    ("patients", "mobile"): Entity.MOBILE,
    ("patients", "alt_no"): Entity.MOBILE,  # vague name
    ("patients", "pincode"): Entity.PINCODE,
    ("patients", "notes"): None,  # free text, 1 row in 10 mentions a phone number
    ("patients", "ref_no"): None,  # 12-digit hospital references
    ("billing", "invoice_no"): None,
    ("billing", "insurer_gstin"): Entity.GSTIN,
    ("billing", "payer_pan"): Entity.PAN,
    ("billing", "upi_id"): Entity.UPI,
    ("billing", "amount"): None,  # 6-digit amounts stored as text
    ("staff", "email"): None,
    ("staff", "phone"): Entity.MOBILE,
    ("staff", "bank_ifsc"): Entity.IFSC,
    ("staff", "employee_code"): None,
    ("staff", "remarks"): Entity.MOBILE,  # free text, half the rows contain a phone number
}


def build(path: Path, seed: int = 2026) -> None:
    rng = random.Random(seed)
    fake = Faker("en_IN")
    fake.seed_instance(seed)

    def value(entity: Entity) -> str:
        return VALUES[entity](rng)

    patients = [
        (
            index,
            fake.name(),
            value(Entity.AADHAAR),
            value(Entity.AADHAAR),
            value(Entity.MOBILE) if rng.random() < 0.8 else None,
            value(Entity.MOBILE),
            value(Entity.PINCODE),
            f"Call phone {value(Entity.MOBILE)}" if index % 10 == 0 else "Fever for two days",
            rng.choice("23456789") + synthetic.digits(rng, 11),
        )
        for index in range(ROWS)
    ]
    billing = [
        (
            index,
            f"INV-{synthetic.pincode(rng)}",
            value(Entity.GSTIN),
            value(Entity.PAN),
            value(Entity.UPI),
            synthetic.pincode(rng),
        )
        for index in range(ROWS)
    ]
    staff = [
        (
            index,
            fake.email(),
            value(Entity.MOBILE),
            value(Entity.IFSC),
            f"EMP{synthetic.digits(rng, 5)}",
            f"Emergency contact {value(Entity.MOBILE)}" if index % 2 else "On leave",
        )
        for index in range(ROWS)
    ]
    db = sqlite3.connect(path)
    with db:
        for table, rows in (("patients", patients), ("billing", billing), ("staff", staff)):
            names = ", ".join(f"{column} TEXT" for name, column in TRUTH if name == table)
            db.execute(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY, {names})")
            marks = ", ".join("?" * len(rows[0]))
            db.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
    db.close()

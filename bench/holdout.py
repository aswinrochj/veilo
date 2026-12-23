"""Dataset v2: checks whether the rules work on wording they were not tuned on.

It was written and frozen before the Phase 5 rule changes. Its labels, sentence shapes and hard
negatives differ from v1, and it adds IFSC look-alikes, which v1 lacks.

python -m bench.holdout --out bench/v2
"""

import argparse
from pathlib import Path

from bench import generate as v1
from bench.samples import save
from veilo import synthetic
from veilo.models import Entity

LABELS: dict[Entity, list[str]] = {
    Entity.AADHAAR: ["aadhaarno", "Aadhaar No.", "adhar_card", "uidai_number", "national_id"],
    Entity.PAN: ["panno", "PAN No.", "pan_number", "deductee_pan", "income_tax_id"],
    Entity.GSTIN: ["gstinno", "GST No.", "seller_gstin", "gst_registration", "tax_reg"],
    Entity.UPI: ["upiid", "UPI ID", "beneficiary_vpa", "collect_from", "phonepe_id"],
    Entity.IFSC: ["ifsccode", "IFSC Code", "beneficiary_ifsc", "neft_code", "bank_branch_code"],
    Entity.MOBILE: ["mobileno", "Mob. No.", "phone_number", "tel", "emergency_contact"],
    Entity.PINCODE: ["pin", "Pin Code", "area_pincode", "postcode", "delivery_pin"],
}

TEMPLATES: dict[str, list[str]] = {
    "env": ["{k}={v}", "export {k}='{v}'"],
    "yaml": ["customer:\n  {k}: {v}\n  city: {city}", "- {k}: '{v}'"],
    "sql": [
        "INSERT INTO people ({k}, city) VALUES ('{v}', '{city}');",
        "UPDATE people SET city = '{city}' WHERE {k} = '{v}';",
    ],
    "xml": ["<{k}>{v}</{k}>", '<person city="{city}" {k}="{v}"/>'],
    "url": ["GET /v1/people?city=3&{k}={v} HTTP/1.1 200"],
    "prose": [
        "Hi {name}, please confirm that your {k} is {v} before Friday.",
        "Customer {name} from {city} shared {k} {v} on the call.",
        "{v} is the {k} we have for {name}.",
        "Order 55231 is on hold until {name} updates {k}: {v}.",
    ],
}

NEGATIVES: v1.Negatives = {
    "invalid_aadhaar": (LABELS[Entity.AADHAAR], v1.bad_aadhaar),
    "invalid_gstin": (LABELS[Entity.GSTIN], v1.bad_gstin),
    "tracking_12_digits": (
        ["awb", "tracking_no", "consignment", "meter_no", "policy_no"],
        lambda rng: rng.choice("23456789") + synthetic.digits(rng, 11),
    ),
    "account_10_digits": (
        ["account_no", "customer_code", "case_no", "imsi_part"],
        lambda rng: rng.choice("6789") + synthetic.digits(rng, 9),
    ),
    "code_like_ifsc": (["batch", "coupon", "asset_tag", "warehouse_bin"], synthetic.ifsc),
    "code_like_pan": (["asset_tag", "coupon", "item_code", "batch"], synthetic.pan),
    "number_6_digits": (["otp", "count", "employee_no", "steps"], synthetic.pincode),
    "handle_like_upi": (
        ["host", "remote", "ssh"],
        lambda rng: f"deploy@{rng.choice(['buildbox', 'staging', 'localhost', 'github'])}",
    ),
}

V2 = v1.Recipe(LABELS, ["value", "x", "col7", "arg", "payload"], TEMPLATES, NEGATIVES)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    target = parser.parse_args().out / "holdout.jsonl"
    if target.exists():
        parser.error(f"{target} is frozen. Choose a new folder.")
    samples = v1.build(seed=90210, per_source=6, recipe=V2)
    save(target, samples)
    print(f"Wrote {len(samples)} samples to {target}")


if __name__ == "__main__":
    main()

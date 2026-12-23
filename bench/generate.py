"""Generate the synthetic part of the benchmark.

The same seed always gives the same file:  python -m bench.generate --seed 2026 --out bench/v1
"""

import argparse
import json
import random
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from faker import Faker
from stdnum import luhn

from bench.samples import Sample, Span, save
from veilo import synthetic
from veilo.models import Entity
from veilo.recognizers.gstin import ALPHABET
from veilo.recognizers.pan import HOLDER_TYPES

Rng = random.Random

# Labels people really use. Some are deliberately NOT in our context lists (adhaar, kyc_id, cell,
# zip...), so the benchmark can show what the rules miss.
LABELS: dict[Entity, list[str]] = {
    Entity.AADHAAR: ["aadhaar", "aadhaar_no", "aadhaarNumber", "uid", "adhaar", "kyc_id"],
    Entity.PAN: ["pan", "pan_no", "customerPan", "PAN card", "tax_pan", "it_number"],
    Entity.GSTIN: ["gstin", "gst_no", "gstNumber", "GSTIN", "supplier_gst", "vendor_tax_no"],
    Entity.UPI: ["upi", "upi_id", "vpa", "gpay", "payeeUpi", "pay_handle"],
    Entity.IFSC: ["ifsc", "ifsc_code", "bank_ifsc", "IFSC", "branchCode", "rtgs_code"],
    Entity.MOBILE: ["mobile", "phone", "contact_no", "mobileNumber", "whatsapp", "cell"],
    Entity.PINCODE: ["pincode", "pin_code", "PIN", "postal_code", "pinCode", "zip"],
}
NEUTRAL = ["value", "data", "field_3", "input", "item", "result"]


def grouped(rng: Rng, n: str) -> str:
    style = rng.random()
    if style < 0.6:
        return n
    return (" " if style < 0.85 else "-").join((n[:4], n[4:8], n[8:]))


def prefixed(rng: Rng, n: str) -> str:
    return rng.choice(["", "", "", "+91", "+91 ", "+91-", "0"]) + n


VALUES: dict[Entity, Callable[[Rng], str]] = {
    Entity.AADHAAR: lambda rng: grouped(rng, synthetic.aadhaar(rng)),
    Entity.PAN: synthetic.pan,
    Entity.GSTIN: synthetic.gstin,
    Entity.UPI: synthetic.upi,
    Entity.IFSC: synthetic.ifsc,
    Entity.MOBILE: lambda rng: prefixed(rng, synthetic.mobile(rng)),
    Entity.PINCODE: synthetic.pincode,
}


# Where a value can appear. {k} is the label, {v} the value, {name} and {city} are filler.
TEMPLATES: dict[str, list[str]] = {
    "code": [
        '{k} = "{v}"',
        "const {k} = '{v}';",
        'logger.debug("{k}=%s", "{v}")',
        'user = User(name="{name}", {k}="{v}")',
        'assert lookup("{v}").{k} is not None',
    ],
    "log": [
        "2026-03-04 10:22:31,104 INFO [worker-2] saved {k}={v} status=ok",
        "2026-03-04T10:22:31Z WARN {k} {v} rejected for {name}",
        "DEBUG request body: {k}: {v}, city: {city}",
        "ERROR invoice 4471 failed, {k}={v}",
        "INFO order_id=88213 customer {k}={v}",
    ],
    "csv": [
        "name,{k},city\n{name},{v},{city}",
        "id,city,{k}\n1042,{city},{v}",
    ],
    "json": [
        '{{"name": "{name}", "{k}": "{v}", "active": true}}',
        '{{"order_id": 88213, "{k}": "{v}"}}',
        '{{"user": {{"city": "{city}", "{k}": "{v}"}}}}',
    ],
}


Negatives = dict[str, tuple[list[str], Callable[[Rng], str]]]


@dataclass(frozen=True)
class Recipe:
    """The words and sentence shapes of one dataset."""

    labels: dict[Entity, list[str]]
    neutral: list[str]
    templates: dict[str, list[str]]
    negatives: Negatives


def fill(
    recipe: Recipe, rng: Rng, fake: Faker, source: str, label: str, value: str
) -> tuple[str, int]:
    """Return the text and the position of the value in it."""
    marker = "\x00"
    text = rng.choice(recipe.templates[source]).format(
        k=label, v=marker, name=fake.first_name(), city=fake.city()
    )
    return text.replace(marker, value), text.index(marker)


def positives(recipe: Recipe, rng: Rng, fake: Faker, per_source: int) -> list[Sample]:
    samples = []
    for entity in Entity:
        for source in recipe.templates:
            for index in range(per_source * 3):
                context = index < per_source * 2  # two thirds have a label
                value = VALUES[entity](rng)
                label = rng.choice(recipe.labels[entity] if context else recipe.neutral)
                text, start = fill(recipe, rng, fake, source, label, value)
                samples.append(
                    Sample(
                        text=text,
                        spans=[Span(start=start, end=start + len(value), entity=entity)],
                        kind="positive",
                        source=source,
                        category=entity.value,
                        context=context,
                    )
                )
    return samples


def mixed_records(recipe: Recipe, rng: Rng, fake: Faker, count: int) -> list[Sample]:
    """One line holding several kinds of personal data."""
    samples = []
    for _ in range(count):
        text, spans = f"customer name={fake.first_name()}", []
        for entity in rng.sample(list(Entity), 3):
            value = VALUES[entity](rng)
            text += f" {rng.choice(recipe.labels[entity])}="
            spans.append(Span(start=len(text), end=len(text) + len(value), entity=entity))
            text += value
        samples.append(
            Sample(
                text=text,
                spans=spans,
                kind="positive",
                source="log",
                category="mixed",
                context=True,
            )
        )
    return samples


# Hard negatives look like personal data but are not.
def bad_aadhaar(rng: Rng) -> str:
    n = synthetic.aadhaar(rng)
    return grouped(rng, n[:-1] + rng.choice([d for d in "0123456789" if d != n[-1]]))


def bad_gstin(rng: Rng) -> str:
    n = synthetic.gstin(rng)
    return n[:-1] + rng.choice([c for c in ALPHABET if not luhn.is_valid(n[:-1] + c, ALPHABET)])


def bad_pan(rng: Rng) -> str:
    n = synthetic.pan(rng)
    wrong = [c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ" if c not in HOLDER_TYPES]
    return n[:3] + rng.choice(wrong) + n[4:]


def email(rng: Rng) -> str:
    user = "".join(rng.choices("abcdefghijklmnopqrstuvwxyz", k=6))
    return f"{user}@{rng.choice(['paytm.com', 'upi.org.in', 'ybl.net', 'okaxis.example'])}"


def hex_token(rng: Rng) -> str:
    if rng.random() < 0.5:
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))
    return f"{rng.getrandbits(160):040x}"


# category -> (labels that give context, value maker). Invalid IDs carry the label of the real ID.
NEGATIVES: Negatives = {
    "invalid_aadhaar": (LABELS[Entity.AADHAAR], bad_aadhaar),
    "invalid_gstin": (LABELS[Entity.GSTIN], bad_gstin),
    "invalid_pan": (LABELS[Entity.PAN], bad_pan),
    "repeated_mobile": (LABELS[Entity.MOBILE], lambda rng: rng.choice("6789") * 10),
    "order_id_12_digits": (
        ["order_id", "orderId", "order", "booking_id", "shipment_no", "txn"],
        lambda rng: rng.choice("23456789") + synthetic.digits(rng, 11),
    ),
    "epoch_timestamp": (
        ["timestamp", "epoch", "created_at", "ts", "expires"],
        lambda rng: str(rng.randint(1_600_000_000, 1_799_999_999)) + rng.choice(["", "000"]),
    ),
    "ticket_10_digits": (
        ["ticket", "txn_id", "ref", "reference", "phone_order"],
        lambda rng: rng.choice("6789") + synthetic.digits(rng, 9),
    ),
    "invoice_number": (
        ["invoice", "invoice_no", "bill_no"],
        lambda rng: rng.choice(["INV-2026-", "INV", ""]) + synthetic.pincode(rng),
    ),
    "part_number_like_pan": (["part_no", "sku", "model", "serial"], synthetic.pan),
    "email_like_upi": (["email", "contact", "support_mail"], email),
    "amount_6_digits": (["amount", "total", "price", "company_code"], synthetic.pincode),
    "uuid_or_hash": (["uuid", "commit", "request_id"], hex_token),
}


def hard_negatives(recipe: Recipe, rng: Rng, fake: Faker, per_source: int) -> list[Sample]:
    samples = []
    for category, (labels, make) in recipe.negatives.items():
        for source in recipe.templates:
            for index in range(per_source * 3):
                context = index < per_source * 2
                label = rng.choice(labels if context else recipe.neutral)
                text, _ = fill(recipe, rng, fake, source, label, make(rng))
                samples.append(
                    Sample(
                        text=text,
                        spans=[],
                        kind="hard_negative",
                        source=source,
                        category=category,
                        context=context,
                    )
                )
    return samples


V1 = Recipe(LABELS, NEUTRAL, TEMPLATES, NEGATIVES)


def build(seed: int, per_source: int = 10, recipe: Recipe = V1) -> list[Sample]:
    rng = Rng(seed)
    fake = Faker("en_IN")
    fake.seed_instance(seed)
    samples = positives(recipe, rng, fake, per_source)
    samples += mixed_records(recipe, rng, fake, per_source * 6)
    samples += hard_negatives(recipe, rng, fake, per_source // 2)
    rng.shuffle(samples)
    return samples


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    target = args.out / "synthetic.jsonl"
    if target.exists():
        parser.error(f"{target} is frozen. Choose a new folder.")
    samples = build(args.seed)
    save(target, samples)
    kinds = {k: sum(s.kind == k for s in samples) for k in ("positive", "hard_negative")}
    print(f"Wrote {len(samples)} samples to {target}: {json.dumps(kinds)}")


if __name__ == "__main__":
    main()

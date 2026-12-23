"""Fakes: replace a value with a realistic one of the same type.

A realistic fake looks exactly like real data, so a second run would replace it again. To avoid
that, each fake is made of a random-looking body and a tag calculated from the body with the secret
salt. is_fake() recalculates the tag to recognise our own work.

A real value can match its tag by chance and be left alone. For a pincode that is 1 in 1,000, for a
mobile or Aadhaar 1 in 100,000.
"""

import random
import re

from stdnum import luhn, verhoeff

from veilo import synthetic
from veilo.models import Entity
from veilo.recognizers.base import normalise
from veilo.recognizers.gstin import ALPHABET
from veilo.redact.hash import keyed_digest

UPI_NAME = "user"


def _tag_rng(salt: str, entity: Entity, body: str) -> random.Random:
    return random.Random(keyed_digest(salt, "tag", entity, body))


def _pan(rng: random.Random, salt: str) -> str:
    body = synthetic.letters(rng, 3) + "P" + synthetic.letters(rng, 1)
    return _complete(Entity.PAN, body, salt)


def _complete(entity: Entity, body: str, salt: str) -> str:
    """Add the tag, and the check digit if this type has one."""
    tag = _tag_rng(salt, entity, body)
    match entity:
        case Entity.AADHAAR:
            number = body + synthetic.digits(tag, 5)
            return number + verhoeff.calc_check_digit(number)
        case Entity.PAN:
            return body + f"{tag.randint(1, 9999):04d}" + synthetic.letters(tag, 1)
        case Entity.GSTIN:
            number = body + tag.choice(ALPHABET[1:]) + "Z"
            return number + luhn.calc_check_digit(number, ALPHABET)
        case Entity.UPI:
            return body + synthetic.digits(tag, 5) + "@upi"
        case Entity.IFSC:
            return body + synthetic.digits(tag, 4)
        case Entity.MOBILE:
            return body + synthetic.digits(tag, 5)
        case Entity.PINCODE:
            return body + synthetic.digits(tag, 3)


def _body(entity: Entity, rng: random.Random, salt: str) -> str:
    match entity:
        case Entity.AADHAAR:
            # Not 9, because 91 followed by ten digits also looks like a +91 mobile number.
            return rng.choice("2345678") + synthetic.digits(rng, 5)
        case Entity.PAN:
            return _pan(rng, salt)[:5]
        case Entity.GSTIN:
            return f"{rng.randint(1, 37):02d}{_pan(rng, salt)}"
        case Entity.UPI:
            return UPI_NAME + synthetic.digits(rng, 5)
        case Entity.IFSC:
            return synthetic.letters(rng, 4) + "0" + synthetic.digits(rng, 2)
        case Entity.MOBILE:
            # Two different digits guarantee the number is not one digit repeated.
            return rng.choice(["68", "79", "86", "97"]) + synthetic.digits(rng, 3)
        case Entity.PINCODE:
            return rng.choice("12345678") + synthetic.digits(rng, 2)


BODY_LENGTH = {
    Entity.AADHAAR: 6,
    Entity.PAN: 5,
    Entity.GSTIN: 12,
    Entity.UPI: len(UPI_NAME) + 5,
    Entity.IFSC: 7,
    Entity.MOBILE: 5,
    Entity.PINCODE: 3,
}


def _core(entity: Entity, value: str) -> str:
    """The part of a value that identifies it, without separators or a +91 prefix."""
    if entity is Entity.UPI:
        return value.lower()
    number = normalise(value)
    return number[-10:] if entity is Entity.MOBILE else number


_SHAPES = {
    Entity.AADHAAR: r"[0-9]{12}",
    Entity.PAN: r"[A-Z]{5}[0-9]{4}[A-Z]",
    Entity.GSTIN: r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{3}",
    Entity.UPI: r"user[0-9]{10}@upi",
    Entity.IFSC: r"[A-Z]{4}0[0-9]{6}",
    Entity.MOBILE: r"[0-9]{10}",
    Entity.PINCODE: r"[0-9]{6}",
}


def is_fake(entity: Entity, value: str, salt: str) -> bool:
    core = _core(entity, value)
    if not re.fullmatch(_SHAPES[entity], core):
        return False
    if entity is Entity.GSTIN and not is_fake(Entity.PAN, core[2:12], salt):
        return False  # a GSTIN has room for only a tiny tag, so also check the PAN inside it
    return core == _complete(entity, core[: BODY_LENGTH[entity]], salt)


def fake_value(entity: Entity, value: str, salt: str) -> str:
    """Return a fake. The same value always gives the same fake, so links between rows survive."""
    rng = random.Random(keyed_digest(salt, "fake", entity, _core(entity, value)))
    return _complete(entity, _body(entity, rng, salt), salt)

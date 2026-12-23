"""Create synthetic IDs that have the correct structure and checksums.

Used by the tests, the benchmark and `veilo redact --mode fake`. The values are random, not taken
from real people. A random number can still, by chance, match one that has been issued.
"""

import random
import string

from stdnum import luhn, verhoeff

from veilo.recognizers.gstin import ALPHABET
from veilo.recognizers.pan import HOLDER_TYPES
from veilo.recognizers.upi import KNOWN_PSPS


def digits(rng: random.Random, count: int) -> str:
    return "".join(rng.choices(string.digits, k=count))


def letters(rng: random.Random, count: int) -> str:
    return "".join(rng.choices(string.ascii_uppercase, k=count))


def aadhaar(rng: random.Random) -> str:
    body = rng.choice("23456789") + digits(rng, 10)
    return body + verhoeff.calc_check_digit(body)


def pan(rng: random.Random) -> str:
    serial = f"{rng.randint(1, 9999):04d}"
    return letters(rng, 3) + rng.choice(HOLDER_TYPES) + letters(rng, 1) + serial + letters(rng, 1)


def gstin(rng: random.Random) -> str:
    body = f"{rng.randint(1, 38):02d}{pan(rng)}{rng.choice(ALPHABET[1:])}Z"
    return body + luhn.calc_check_digit(body, ALPHABET)


def upi(rng: random.Random) -> str:
    name = "".join(rng.choices(string.ascii_lowercase, k=rng.randint(4, 9)))
    return f"{name}{digits(rng, 2)}@{rng.choice(sorted(KNOWN_PSPS))}"


def ifsc(rng: random.Random) -> str:
    return letters(rng, 4) + "0" + digits(rng, 6)


def mobile(rng: random.Random) -> str:
    while True:
        number = rng.choice("6789") + digits(rng, 9)
        if len(set(number)) > 1:
            return number


def pincode(rng: random.Random) -> str:
    return rng.choice("123456789") + digits(rng, 5)

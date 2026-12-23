"""Hashing: replace a value with a keyed code. The same value always gives the same code.

A plain hash is not safe here: there are few enough Aadhaar or mobile numbers to hash them all and
look the answer up. HMAC mixes in a secret salt, so the lookup is impossible without it.
"""

import hashlib
import hmac

from veilo.recognizers.base import normalise

PREFIX = "veilo_h:"
HEX_CHARS = 32  # 128 bits, far more than needed to avoid two values sharing a code


def keyed_digest(salt: str, *parts: str) -> bytes:
    return hmac.new(salt.encode(), "\x1f".join(parts).encode(), hashlib.sha256).digest()


def hash_value(value: str, salt: str) -> str:
    return PREFIX + keyed_digest(salt, "hash", normalise(value)).hex()[:HEX_CHARS]

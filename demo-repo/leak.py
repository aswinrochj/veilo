"""A tiny clinic app with planted leaks. Every ID here is synthetic."""

import logging

logger = logging.getLogger("clinic")


def register_patient(name: str, aadhaar: str) -> dict[str, str]:
    # LEAK 1: a real-looking Aadhaar left behind in a debug line.
    logger.debug("registering test patient, aadhaar=%s", "632814561654")
    return {"name": name, "aadhaar_last4": aadhaar[-4:]}


def latest_order() -> dict[str, str]:
    # NOT a leak: a 12-digit order number that happens to pass the Aadhaar checksum.
    return {"order_id": "955087230580", "status": "shipped"}

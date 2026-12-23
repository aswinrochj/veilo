"""Masking: hide everything except the last four characters."""

VISIBLE = 4


def mask(value: str) -> str:
    """234567890123 -> ********0123. Values of four characters or fewer are fully hidden."""
    if len(value) <= VISIBLE:
        return "*" * len(value)
    return "*" * (len(value) - VISIBLE) + value[-VISIBLE:]

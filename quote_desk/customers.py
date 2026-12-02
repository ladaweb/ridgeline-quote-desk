"""Identify which customer sent a document."""

import re


def _squash(text: str) -> str:
    """Lowercase with spaces and punctuation removed."""
    return re.sub(r"[\W_]+", "", text.lower())


def find_customer(text: str, customers: dict[str, dict[str, str]]) -> tuple[str | None, str | None]:
    """Return (customer_id, customer_name) for the customer named in the text.

    `customers` is the dict from catalog.load_customers(). If several names
    appear, the one mentioned first wins. Returns (None, None) if none do.
    """
    haystack = _squash(text)
    matches = []
    for customer_id, row in customers.items():
        position = haystack.find(_squash(row["name"]))
        if position >= 0:
            matches.append((position, customer_id, row["name"]))
    if not matches:
        return None, None
    _, customer_id, name = min(matches)
    return customer_id, name

"""Load the reference CSVs into plain dicts. All values stay as strings.

Only the three CSVs below are read; the pipeline never touches data/answer_key.
"""

import csv
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_products(data_dir: Path = DATA_DIR) -> dict[str, dict[str, str]]:
    """Product rows keyed by Ridgeline part number."""
    return {row["part_number"]: row for row in _read_csv(data_dir / "products.csv")}


def load_cross_reference(data_dir: Path = DATA_DIR) -> dict[str, list[dict[str, str]]]:
    """Cross-reference rows keyed by competitor part number.

    Each value is a list, so a number listed more than once is not overwritten.
    """
    table: dict[str, list[dict[str, str]]] = {}
    for row in _read_csv(data_dir / "cross_reference.csv"):
        table.setdefault(row["competitor_part_number"], []).append(row)
    return table


def load_customers(data_dir: Path = DATA_DIR) -> dict[str, dict[str, str]]:
    """Customer rows keyed by customer id."""
    return {row["customer_id"]: row for row in _read_csv(data_dir / "customers.csv")}


def load_catalog(data_dir: Path = DATA_DIR) -> dict:
    """The tables the matcher needs."""
    return {
        "products": load_products(data_dir),
        "cross_reference": load_cross_reference(data_dir),
    }

"""Draft quote lines for every RFQ in data/rfqs.

Run with: python -m quote_desk.run
"""

from pathlib import Path

from quote_desk.catalog import DATA_DIR, load_catalog, load_customers
from quote_desk.config import REVIEW_THRESHOLD
from quote_desk.customers import find_customer
from quote_desk.extract_tables import document_text, extract_rows
from quote_desk.extract_text import extract_text_rfq
from quote_desk.match import match_row
from quote_desk.schema import LineItem, RFQDraft

RFQ_DIR = DATA_DIR / "rfqs"
OUTPUT_DIR = DATA_DIR.parent / "outputs"


def draft_rfq(path: Path, catalog: dict, customers: dict) -> RFQDraft:
    """Extract and match one RFQ file."""
    suffix = path.suffix.lower()
    if suffix in (".png", ".jpg"):
        return _placeholder(path, "stub", "photo source: needs OCR or a vision model")
    if suffix in (".pdf", ".xlsx"):
        text = document_text(path)
        rows, non_item_rows = extract_rows(path)
    elif suffix == ".txt":
        text = path.read_text(encoding="utf-8-sig")
        rows, non_item_rows = extract_text_rfq(text)
    else:
        raise ValueError(f"unsupported file type: {path.suffix}")

    customer_id, customer_name = find_customer(text, customers)
    lines = []
    previous_row = None
    for number, row in enumerate(rows, start=1):
        lines.append(_line(number, row, match_row(row, catalog, previous_row)))
        previous_row = row
    return RFQDraft(
        rfq_id=path.stem,
        customer_id=customer_id,
        customer_name=customer_name,
        lines=lines,
        non_item_rows=non_item_rows,
    )


def run(rfq_dir: Path = RFQ_DIR, output_dir: Path = OUTPUT_DIR) -> None:
    """Write one JSON draft per file in rfq_dir and print a summary line for each."""
    catalog = load_catalog()
    customers = load_customers()
    output_dir.mkdir(parents=True, exist_ok=True)
    for path in sorted(rfq_dir.iterdir()):
        if not path.is_file() or path.name.startswith((".", "~$")):  # system and lock files
            continue
        try:
            draft = draft_rfq(path, catalog, customers)
        except Exception as error:  # one bad file must not stop the others
            draft = _placeholder(path, "extraction_failed", f"{type(error).__name__}: {error}")
        (output_dir / f"{path.stem}.json").write_text(
            draft.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        review = sum(line.needs_review for line in draft.lines)
        print(
            f"{path.stem}: {len(draft.lines)} lines, "
            f"{len(draft.lines) - review} auto-accepted, {review} need review"
        )


def _line(number: int, row: dict, match: dict) -> LineItem:
    # Extraction flags (text RFQs only) plus matching flags, without repeats.
    flags = list(dict.fromkeys(row.get("flags", []) + match["flags"]))
    return LineItem(
        line=number,
        as_written=row["as_written"] or "(no part number or description)",
        quantity=row["quantity"],
        unit=match["unit"],
        ridgeline_part_number=match["ridgeline_part_number"],
        match_method=match["match_method"],
        confidence=match["confidence"],
        needs_review=match["confidence"] < REVIEW_THRESHOLD or bool(flags),
        flags=flags,
        note=match["note"],
    )


def _placeholder(path: Path, flag: str, note: str) -> RFQDraft:
    """A single line standing in for an RFQ that could not be read."""
    line = LineItem(
        line=1,
        as_written="entire RFQ",
        confidence=0.0,
        needs_review=True,
        flags=[flag],
        note=note,
    )
    return RFQDraft(rfq_id=path.stem, lines=[line])


if __name__ == "__main__":
    run()

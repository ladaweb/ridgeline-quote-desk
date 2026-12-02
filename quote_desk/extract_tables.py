"""Extract item rows from tabular RFQs (.pdf and .xlsx).

Columns are located by matching header names, never by fixed positions.
"""

from pathlib import Path

import openpyxl
import pdfplumber

HEADER_SYNONYMS = {
    "part_number": {"item #", "supplier part #", "part #", "part"},
    "description": {"desc", "desc.", "description"},
    "quantity": {"qty", "quantity"},
    "unit": {"uom", "unit"},
    "notes": {"notes"},
}


def extract_rows(path) -> tuple[list[dict], list[str]]:
    """Return (rows, non_item_rows) for a .pdf or .xlsx file.

    A row with neither a quantity nor a part number is not an item; its text
    goes to non_item_rows. Raises ValueError if no header row is found.
    """
    rows, non_item_rows = [], []
    header_found = False
    for table in _read_tables(Path(path)):
        columns = None
        for cells in table:
            cells = [_clean(cell) for cell in cells]
            header = _match_header(cells)
            if header:  # also skips a header repeated on a later page
                columns, header_found = header, True
            elif columns and any(cells):
                _add_row(cells, columns, rows, non_item_rows)
    if not header_found:
        raise ValueError(f"no header row found in {path}")
    return rows, non_item_rows


def document_text(path) -> str:
    """All text in a .pdf or .xlsx file, including text outside the tables."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        with pdfplumber.open(path) as pdf:
            return "\n".join(page.extract_text() or "" for page in pdf.pages)
    return "\n".join(
        " ".join(_clean(cell) for cell in row) for table in _read_tables(path) for row in table
    )


def _read_tables(path: Path) -> list[list]:
    """Raw tables: one per PDF table, or one per worksheet."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with pdfplumber.open(path) as pdf:
            return [table for page in pdf.pages for table in page.extract_tables()]
    if suffix == ".xlsx":
        workbook = openpyxl.load_workbook(path, data_only=True)
        return [list(sheet.iter_rows(values_only=True)) for sheet in workbook.worksheets]
    raise ValueError(f"unsupported file type: {path.suffix}")


def _clean(cell) -> str:
    """Cell value as a single-line string; empty cells become ""."""
    return "" if cell is None else " ".join(str(cell).split())


def _match_header(cells: list[str]) -> dict[str, int] | None:
    """Map field name -> column index if this row is a header row, else None."""
    columns = {}
    for index, cell in enumerate(cells):
        for field, synonyms in HEADER_SYNONYMS.items():
            if cell.lower() in synonyms:
                columns.setdefault(field, index)
    is_header = "quantity" in columns and ("part_number" in columns or "description" in columns)
    return columns if is_header else None


def _add_row(cells, columns, rows, non_item_rows) -> None:
    values = {
        field: cells[columns[field]] if field in columns and columns[field] < len(cells) else ""
        for field in HEADER_SYNONYMS
    }
    if not values["quantity"] and not values["part_number"]:
        non_item_rows.append(" ".join(c for c in cells if c))
        return
    as_written = " ".join(v for v in (values["part_number"], values["description"]) if v)
    rows.append(
        {
            "part_number": values["part_number"] or None,
            "description": values["description"] or None,
            "quantity": _to_int(values["quantity"]),
            "unit": values["unit"] or None,
            "notes": values["notes"] or None,
            "as_written": as_written,
            "refers_to_previous": values["description"].lower().startswith("same as above"),
        }
    )


def _to_int(text: str) -> int | None:
    """Whole-number quantity, or None if it is missing or not clearly a whole number."""
    try:
        number = float(text.replace(",", ""))
    except ValueError:
        return None
    return int(number) if number.is_integer() else None

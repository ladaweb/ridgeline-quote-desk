from quote_desk.catalog import DATA_DIR, load_customers
from quote_desk.customers import find_customer
from quote_desk.extract_tables import document_text, extract_rows

RFQS = DATA_DIR / "rfqs"


def _customer_id(path):
    return find_customer(document_text(path), load_customers())[0]


def test_clearwater_pdf():
    path = RFQS / "rfq_02_clearwater.pdf"
    rows, _ = extract_rows(path)
    assert len(rows) == 6
    assert _customer_id(path) == "C1007"


def test_tricounty_xlsx():
    path = RFQS / "rfq_03_tricounty.xlsx"
    rows, non_item_rows = extract_rows(path)
    assert len(rows) == 8
    assert len(non_item_rows) == 1
    assert _customer_id(path) == "C1010"
    assert rows[2]["refers_to_previous"] is True
    assert [r["refers_to_previous"] for r in rows].count(True) == 1


def test_find_customer_ignores_spaces_and_punctuation():
    customers = load_customers()
    assert find_customer("buyer@granitepeakmining.example", customers) == ("C1008", "Granite Peak Mining")
    assert find_customer("no known company here", customers) == (None, None)

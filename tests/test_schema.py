import pytest
from pydantic import ValidationError

from quote_desk.schema import LineItem

VALID = {
    "line": 1,
    "as_written": "20 ea 6204-2RS bearings",
    "quantity": 20,
    "unit": "EA",
    "ridgeline_part_number": "RL171482",
    "match_method": "description",
    "confidence": 0.9,
    "needs_review": False,
    "flags": [],
    "note": None,
}


def test_valid_line_passes():
    assert LineItem(**VALID).model_dump() == VALID


@pytest.mark.parametrize(
    "field, value",
    [("confidence", 1.5), ("match_method", "guess"), ("as_written", "")],
)
def test_invalid_value_fails(field, value):
    with pytest.raises(ValidationError) as error:
        LineItem(**{**VALID, field: value})
    assert error.value.errors()[0]["loc"] == (field,)

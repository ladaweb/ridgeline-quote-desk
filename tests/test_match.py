import pytest

from quote_desk.catalog import load_catalog
from quote_desk.match import match_row

CATALOG = load_catalog()


def _match(description, part_number=None, previous_row=None, **extra):
    row = {"part_number": part_number, "description": description, **extra}
    return match_row(row, CATALOG, previous_row)


@pytest.mark.parametrize(
    "description, expected",
    [
        ("6204-2RS bearings", "RL171482"),  # not a 6205
        ('1/2-13 x 2" grade 8 hex bolts', "RL165435"),  # not grade 5
    ],
)
def test_description_match(description, expected):
    result = _match(description)
    assert result["ridgeline_part_number"] == expected
    assert result["match_method"] == "description"


def test_discontinued_cross_reference_is_replaced():
    result = _match("JIC -08 x 1/2 NPT 90 elbow", part_number="APX-HF-JIC08-90")
    assert result["ridgeline_part_number"] == "RL120374"
    assert result["match_method"] == "cross_reference"
    assert "discontinued_replaced" in result["flags"]
    assert result["note"] == "RL150432 is discontinued; substituted RL120374"


@pytest.mark.parametrize(
    "description, part_number, flag",
    [
        ("Chlorine residual test kit", "NF-999120", "not_carried"),
        ("Chlorine residual test kit", None, "not_carried"),
        ("Same grease cartridges as last order", None, "needs_human_review"),
    ],
)
def test_no_match(description, part_number, flag):
    result = _match(description, part_number)
    assert result["ridgeline_part_number"] is None
    assert result["match_method"] is None
    assert result["confidence"] == 0.0
    assert result["flags"] == [flag]


def test_ambiguous_cross_reference_is_uncertain():
    result = _match("tubing", part_number="nf 610338")  # spacing and case ignored
    assert result["confidence"] == 0.6
    assert result["flags"] == ["xref_uncertain"]


def test_ridgeline_number_in_text():
    result = _match("RL159429")
    assert (result["match_method"], result["confidence"], result["unit"]) == (
        "ridgeline_part_number", 0.99, "BX")


def test_same_as_above_uses_previous_description_and_new_size():
    previous = {"part_number": "NF-220420", "description": '1" brass ball valve FP'}
    result = _match('same as above but 1/2"', previous_row=previous, refers_to_previous=True)
    assert result["ridgeline_part_number"] == "RL172063"


def test_quantity_is_ignored():
    assert _match("6204-2RS bearings", quantity=6205) == _match("6204-2RS bearings", quantity=1)


@pytest.mark.parametrize(
    "description, expected",
    [("A42 v-belts", "RL112676"), ("5HP TEFC motor, 1800 rpm", "RL110322")],
)
def test_plurals_and_glued_units(description, expected):
    assert _match(description)["ridgeline_part_number"] == expected


def test_food_grade_without_hyphen():
    assert _match("food grade grease cartridges")["ridgeline_part_number"] == "RL184696"

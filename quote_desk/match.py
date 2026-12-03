"""Match one extracted RFQ row to a Ridgeline product.

Matching looks at part_number and description only, never at the quantity.
"""

import re

from rapidfuzz import fuzz

XREF_UNCERTAIN_NOTES = ("close sub", "pkg qty differs")
MIN_SCORE = 60
CLOSE_SCORE_GAP = 5
UNIT_MAP = {
    "ea": "EA", "each": "EA", "box": "BX", "boxes": "BX", "case": "CS",
    "cases": "CS", "pair": "PR", "pail": "EA",
}

_RL_NUMBER = re.compile(r"\bRL[\s-]?(\d{6})\b", re.IGNORECASE)
_EARLIER_ORDER = re.compile(r"\b(last order|the usual|as before)\b", re.IGNORECASE)
# "..., 2 boxes" at the end of a line is a quantity, not part of the product.
_TRAILING_QUANTITY = re.compile(r"[,\s-]+\d+\s*(?:box(?:es)?|cases?)\s*$", re.IGNORECASE)


def match_row(row: dict, catalog: dict, previous_row: dict | None = None) -> dict:
    """Return ridgeline_part_number, match_method, confidence, flags, note and unit.

    `catalog` comes from catalog.load_catalog(). `previous_row` is only used
    when row["refers_to_previous"] is true.
    """
    part_number = (row.get("part_number") or "").strip()
    description = (row.get("description") or "").strip()
    text = f"{part_number} {description}".strip()
    products = catalog["products"]

    # 1. Competitor cross-reference
    found = _match_cross_reference(part_number, description, catalog)
    if found:
        return _matched(row, products, "cross_reference", *found)

    # 2. Ridgeline part number
    for digits in _RL_NUMBER.findall(text):
        if f"RL{digits}" in products:
            return _matched(row, products, "ridgeline_part_number", f"RL{digits}", 0.99)

    # 3. Reference to an earlier order
    phrase = _EARLIER_ORDER.search(text)
    if phrase:
        return _unmatched(
            row, "needs_human_review",
            f'Refers to an earlier order ("{phrase[0]}"); no order history is available.',
        )

    # 4. Description
    if row.get("refers_to_previous"):
        if not previous_row:
            return _unmatched(row, "needs_human_review", "Refers to a previous line, but there is none.")
        query = _combine(previous_row.get("description") or "", description)
    else:
        # A competitor's code that is not cross-referenced says nothing about our products.
        own_number = "" if _is_competitor_code(part_number, catalog) else part_number
        query = f"{own_number} {description}"
    found = _match_description(query, products)
    if found:
        return _matched(row, products, "description", *found)

    # 5. Nothing
    return _unmatched(row, "not_carried")


def _match_cross_reference(part_number, description, catalog):
    """(target, confidence, flags, note) for a known competitor number, else None."""
    table = {_key(number): rows for number, rows in catalog["cross_reference"].items()}
    # The whole part number first, then single words (free text may hold the code).
    for candidate in [part_number, *part_number.split(), *description.split()]:
        entries = table.get(_key(candidate.strip("(),.;:")))
        if entries:
            break
    else:
        return None

    targets = list(dict.fromkeys(e["ridgeline_part_number"] for e in entries))
    notes = [e["notes"] for e in entries if e["notes"]]
    uncertain = len(targets) > 1 or any(n.lower() in XREF_UNCERTAIN_NOTES for n in notes)
    # With several targets, suggest the one whose description is closest.
    wanted = _normalise(description)
    target = max(
        targets,
        key=lambda t: fuzz.token_set_ratio(wanted, _normalise(catalog["products"][t]["description"])),
    )
    if not uncertain:
        return target, 0.95, [], None
    note = "Cross-reference is uncertain"
    if len(targets) > 1:
        note += f"; maps to {' or '.join(targets)}"
    if notes:
        note += f" ({'; '.join(notes)})"
    return target, 0.6, ["xref_uncertain"], note + "."


def _match_description(query: str, products: dict):
    """(target, confidence) for the best product holding every spec token, else None."""
    wanted = _normalise(_TRAILING_QUANTITY.sub("", query.strip()))
    specs = [t for t in wanted.split() if any(c.isdigit() for c in t)]
    scored = []
    for number, product in products.items():
        offered = _normalise(product["description"])
        if all(_has_spec(spec, offered.split()) for spec in specs):
            score = fuzz.token_set_ratio(wanted, offered)
            # Prefer an active product when scores tie.
            scored.append((score, product["status"] == "active", number))
    if not scored:
        return None
    scored.sort(reverse=True)
    best, _, target = scored[0]
    if best < MIN_SCORE:
        return None
    confidence = best / 100
    if len(scored) > 1 and best - scored[1][0] <= CLOSE_SCORE_GAP:
        confidence -= 0.2
    return target, confidence


def _has_spec(spec: str, tokens: list[str]) -> bool:
    """Is `spec` a whole token, or the start of one?

    The start must end at a boundary: "3/8" matches "3/8-16", but "1" does not
    match "10" or the mixed number "1-1/2", and "b5" does not match "b55".
    """
    for token in tokens:
        if token == spec:
            return True
        if token.startswith(spec):
            rest = token[len(spec):]
            mixed_number = spec.isdigit() and re.match(r"-\d+/\d+", rest)
            if not rest[0].isalnum() and rest[0] not in "./" and not mixed_number:
                return True
    return False


def _normalise(text: str) -> str:
    text = text.lower().replace("”", '"').replace("“", '"')
    text = re.sub(r'(\d)\s*"', r"\1 in ", text)                     # 2" -> 2 in
    text = re.sub(r"\bgr\.?\s*(\d)", r"grade \1", text)             # gr5 -> grade 5
    text = re.sub(r"(?<![\w/.-])(\d+)\s+(\d+/\d+)", r"\1-\2", text)  # 1 1/2 -> 1-1/2
    text = re.sub(r"(\d)\s*#", r"\1 lb ", text)                     # 150# -> 150 lb
    text = re.sub(r"\bfp\b", "full port", text)
    text = re.sub(r"(?<=[a-z]{2})-(?=[a-z]{2})", " ", text)          # food-grade -> food grade
    text = re.sub(r"(\d)hp\b", r"\1 hp", text)                       # 5hp -> 5 hp
    text = re.sub(r"\b([a-z-]{3,}[a-rt-z])s\b", r"\1", text)         # belts -> belt
    words = (w.strip(".;:#") for w in re.split(r"[\s,()]+", text))
    return " ".join(w for w in words if w)


def _combine(previous: str, current: str) -> str:
    """The previous description with its size swapped for the size in `current`."""
    previous = _normalise(previous)
    words = _normalise(current).split()
    size = next((w for w in words if any(c.isdigit() for c in w)), None)
    if size is None:
        return previous
    inches = r"\S*\d\S*(?= in\b)"
    pattern = inches if re.search(inches, previous) else r"\S*\d\S*"
    combined, replaced = re.subn(pattern, lambda _: size, previous, count=1)
    return combined if replaced else f"{size} {previous}"


def _key(part_number: str) -> str:
    return re.sub(r"[\s-]", "", part_number).upper()


def _is_competitor_code(part_number: str, catalog: dict) -> bool:
    """Does it start like the competitor numbers we know (APX, NF, MRD)?"""
    prefixes = {re.match(r"[A-Za-z]*", n)[0].upper() for n in catalog["cross_reference"]}
    return re.match(r"[A-Za-z]*", part_number)[0].upper() in prefixes - {""}


def _matched(row, products, method, target, confidence, flags=(), note=None) -> dict:
    flags = list(flags)
    product = products[target]
    if product["status"] == "discontinued":
        replacement = product["replaced_by"]
        if replacement in products:
            substitution = f"{target} is discontinued; substituted {replacement}"
            target, product = replacement, products[replacement]
            flags.append("discontinued_replaced")
        else:
            substitution = f"{target} is discontinued and has no replacement"
            flags.append("needs_human_review")
        note = f"{note} {substitution}" if note else substitution
    return {
        "ridgeline_part_number": target,
        "match_method": method,
        "confidence": round(max(confidence, 0.0), 2),
        "flags": flags,
        "note": note,
        "unit": product["unit"],
    }


def _unmatched(row, flag, note=None) -> dict:
    unit = (row.get("unit") or "").strip()
    return {
        "ridgeline_part_number": None,
        "match_method": None,
        "confidence": 0.0,
        "flags": [flag],
        "note": note,
        "unit": UNIT_MAP.get(unit.lower(), unit.upper() or None),
    }

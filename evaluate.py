"""Score outputs/ against the answer keys. Run with: python evaluate.py

This is the only code allowed to read data/answer_key.
"""

import json
from pathlib import Path

from quote_desk.config import REVIEW_THRESHOLD

ROOT = Path(__file__).resolve().parent
ANSWER_DIR = ROOT / "data" / "answer_key"
OUTPUT_DIR = ROOT / "outputs"
RESULTS_FILE = ROOT / "evaluation" / "results.json"
SWEEP_THRESHOLDS = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.95]


def evaluate(answers: list[dict], outputs: dict[str, dict]) -> tuple[dict, list[dict]]:
    """Return (results, wrong_lines). `outputs` maps rfq_id to a drafted RFQ.

    Lines are aligned by line number. All RFQs are pooled, so every line weighs
    the same. A ratio with nothing to divide by is 0.0 for the three headline
    metrics and null elsewhere.
    """
    pairs = []  # (rfq_id, line number, expected or None, predicted or None)
    mismatches = 0
    for answer in answers:
        rfq_id = answer["rfq_id"]
        expected = {line["line"]: line for line in answer["lines"]}
        predicted = {line["line"]: line for line in outputs.get(rfq_id, {}).get("lines", [])}
        mismatches += len(expected) != len(predicted)
        for number in sorted(expected.keys() | predicted.keys()):
            pairs.append((rfq_id, number, expected.get(number), predicted.get(number)))

    expected_pairs = [(e, p or {}) for _, _, e, p in pairs if e]
    predicted_pairs = [(e or {}, p) for _, _, e, p in pairs if p]

    correct = sum(_part_correct(e, p) for e, p in predicted_pairs)
    with_part = sum(p["ridgeline_part_number"] is not None for _, p in predicted_pairs)
    expected_with_part = sum(e["expected_part_number"] is not None for e, _ in expected_pairs)
    sweep = [{"threshold": t, **_auto_accept(predicted_pairs, t)} for t in SWEEP_THRESHOLDS]

    results = {
        "threshold": REVIEW_THRESHOLD,
        "extraction_accuracy": _ratio(
            sum(_extraction_correct(e, p) for e, p in expected_pairs), len(expected_pairs), 0.0
        ),
        "match_precision": _ratio(correct, with_part, 0.0),
        "match_recall": _ratio(correct, expected_with_part, 0.0),
        "additional_metrics": {
            "as_written_match_rate": _ratio(
                sum(_as_written_matches(e, p) for e, p in expected_pairs), len(expected_pairs)
            ),
            "correct_abstentions": sum(
                bool(p) and e["expected_part_number"] is None and p["ridgeline_part_number"] is None
                for e, p in expected_pairs
            ),
            "expected_abstentions": len(expected_pairs) - expected_with_part,
            "review_rate": _ratio(
                sum(p["needs_review"] for _, p in predicted_pairs), len(predicted_pairs)
            ),
            "auto_accept_precision": _auto_accept(predicted_pairs, REVIEW_THRESHOLD)["precision"],
            "line_count_mismatches": mismatches,
            "threshold_sweep": sweep,
        },
    }
    wrong = [
        {"rfq_id": rfq_id, "line": number, "expected": e, "got": p}
        for rfq_id, number, e, p in pairs
        if not (e and p and _extraction_correct(e, p)
                and e["expected_part_number"] == p["ridgeline_part_number"])
    ]
    return results, wrong


def _part_correct(expected: dict, got: dict) -> bool:
    part = expected.get("expected_part_number")
    return part is not None and got.get("ridgeline_part_number") == part


def _extraction_correct(expected: dict, got: dict) -> bool:
    return bool(got) and (
        got["quantity"] == expected["quantity"]
        and (got["unit"] or "").upper() == (expected["unit"] or "").upper()
    )


def _as_written_matches(expected: dict, got: dict) -> bool:
    a, b = expected["as_written"].lower(), got.get("as_written", "").lower()
    return bool(a and b) and (a in b or b in a)


def _auto_accept(predicted_pairs: list, threshold: float) -> dict:
    """Lines accepted without review at this threshold, and how many are right.

    A line with no matching answer line counts as wrong.
    """
    accepted = [
        (e, p) for e, p in predicted_pairs if p["confidence"] >= threshold and not p["flags"]
    ]
    right = sum(
        bool(e) and e["expected_part_number"] == p["ridgeline_part_number"] for e, p in accepted
    )
    return {"auto_accepted": len(accepted), "precision": _ratio(right, len(accepted))}


def _ratio(part: int, whole: int, empty=None):
    return round(part / whole, 4) if whole else empty


def _print_report(results: dict, wrong: list[dict]) -> None:
    extra = results["additional_metrics"]
    print(f"{'metric':28}value")
    for name in ("threshold", "extraction_accuracy", "match_precision", "match_recall"):
        print(f"{name:28}{_show(results[name])}")
    for name, value in extra.items():
        if name != "threshold_sweep":
            print(f"{name:28}{_show(value)}")

    print(f"\n{'threshold':12}{'auto-accepted':16}precision")
    for row in extra["threshold_sweep"]:
        print(f"{row['threshold']:<12}{row['auto_accepted']:<16}{_show(row['precision'])}")

    print(f"\nWrong lines: {len(wrong)}")
    for item in wrong:
        expected, got = item["expected"], item["got"]
        want = (f"{expected['expected_part_number']} {expected['quantity']} {expected['unit']}"
                if expected else "no such line")
        have = (f"{got['ridgeline_part_number']} {got['quantity']} {got['unit']}"
                if got else "no such line")
        confidence = got["confidence"] if got else "-"
        print(f"  {item['rfq_id']} line {item['line']}: expected {want}, got {have}, "
              f"confidence {confidence}")


def _show(value) -> str:
    if value is None:
        return "n/a"
    return f"{value:.4f}" if isinstance(value, float) else str(value)


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> None:
    answers = [_read_json(path) for path in sorted(ANSWER_DIR.glob("*.json"))]
    outputs = {}
    for answer in answers:
        path = OUTPUT_DIR / f"{answer['rfq_id']}.json"
        if path.is_file():
            outputs[answer["rfq_id"]] = _read_json(path)
        else:
            print(f"warning: {path.name} is missing; its lines count as wrong")
    results, wrong = evaluate(answers, outputs)
    _print_report(results, wrong)
    RESULTS_FILE.parent.mkdir(exist_ok=True)
    RESULTS_FILE.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {RESULTS_FILE.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()

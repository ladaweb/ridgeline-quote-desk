"""Uses made-up answers: tests never read data/answer_key."""

from evaluate import evaluate


def _expected(line, part, quantity=1):
    return {"line": line, "as_written": f"item {line}", "quantity": quantity, "unit": "EA",
            "expected_part_number": part}


def _got(line, part, confidence, flags=(), quantity=1):
    return {"line": line, "as_written": f"ITEM {line}", "quantity": quantity, "unit": "EA",
            "ridgeline_part_number": part, "confidence": confidence, "flags": list(flags),
            "needs_review": confidence < 0.8 or bool(flags)}


def test_metrics(monkeypatch):
    # The expected values assume 0.8, whatever config.py currently says.
    monkeypatch.setattr("evaluate.REVIEW_THRESHOLD", 0.8)
    answers = [{"rfq_id": "r", "lines": [
        _expected(1, "A"), _expected(2, "B"), _expected(3, None), _expected(4, "D")]}]
    outputs = {"r": {"lines": [
        _got(1, "A", 0.95), _got(2, "X", 0.85, quantity=9), _got(3, None, 0.0, ["not_carried"])]}}

    results, wrong = evaluate(answers, outputs)
    extra = results["additional_metrics"]

    assert results["extraction_accuracy"] == 0.5
    assert results["match_precision"] == 0.5
    assert results["match_recall"] == 0.3333
    assert extra["correct_abstentions"] == 1
    assert extra["line_count_mismatches"] == 1
    assert extra["auto_accept_precision"] == 0.5
    assert extra["threshold_sweep"][-1] == {"threshold": 0.95, "auto_accepted": 1, "precision": 1.0}
    assert [w["line"] for w in wrong] == [2, 4]

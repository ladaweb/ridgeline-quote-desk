import json

from quote_desk.run import run


def test_stub_and_failure_do_not_stop_the_run(tmp_path, capsys):
    rfqs, out = tmp_path / "rfqs", tmp_path / "outputs"
    rfqs.mkdir()
    (rfqs / "a_broken.pdf").write_bytes(b"not a pdf")
    (rfqs / "b_photo.png").write_bytes(b"")

    run(rfqs, out)

    for name, flag in [("a_broken", "extraction_failed"), ("b_photo", "stub")]:
        draft = json.loads((out / f"{name}.json").read_text(encoding="utf-8"))
        (line,) = draft["lines"]
        assert draft["rfq_id"] == name
        assert (line["flags"], line["needs_review"], line["as_written"]) == ([flag], True, "entire RFQ")
        assert line["note"]
    assert capsys.readouterr().out.count("1 lines, 0 auto-accepted, 1 need review") == 2

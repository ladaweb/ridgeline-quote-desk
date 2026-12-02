import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import anthropic
import pytest

from quote_desk import extract_text

SOURCE = """Hi team,
- 20 ea   Widget A
Widget B x 3
Widget C qty 24
Thanks"""


@pytest.fixture
def client(monkeypatch):
    """A mocked Anthropic client; the real .env is never read."""
    monkeypatch.setattr(extract_text, "load_dotenv", lambda *args, **kwargs: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("ANTHROPIC_MODEL", "test-model")
    mock = MagicMock()
    monkeypatch.setattr(extract_text.anthropic, "Anthropic", MagicMock(return_value=mock))
    return mock


def _reply(text, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)]
    )


def _item(as_written, changed=False, quantity=20):
    return {
        "as_written": as_written,
        "part_number": None,
        "description": "Widget",
        "quantity": quantity,
        "unit": None,
        "changed_in_thread": changed,
    }


def test_model_rows_and_flags(client):
    items = [_item("- 20 EA widget a"), _item("Widget B x 3", changed=True), _item("Widget Z", quantity=None)]
    client.messages.create.return_value = _reply(json.dumps({"items": items, "non_item_rows": ["Thanks"]}))

    rows, non_item_rows = extract_text.extract_text_rfq(SOURCE)

    assert [r["flags"] for r in rows] == [[], ["changed_in_thread"], ["not_in_source"]]
    assert rows[2]["quantity"] is None
    assert non_item_rows == ["Thanks"]
    assert client.messages.create.call_args.kwargs["model"] == "test-model"


def _assert_fallback(rows):
    assert [(r["description"], r["quantity"], r["unit"]) for r in rows] == [
        ("Widget A", 20, "EA"),
        ("Widget B", 3, None),
        ("Widget C", 24, None),
    ]
    assert all(r["flags"] == ["fallback_parser"] for r in rows)


@pytest.mark.parametrize("variable", ["ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"])
def test_missing_setting_falls_back(client, monkeypatch, variable):
    monkeypatch.delenv(variable)
    _assert_fallback(extract_text.extract_text_rfq(SOURCE)[0])
    client.messages.create.assert_not_called()


def test_api_error_falls_back(client):
    client.messages.create.side_effect = anthropic.APIConnectionError(request=MagicMock())
    _assert_fallback(extract_text.extract_text_rfq(SOURCE)[0])


@pytest.mark.parametrize(
    "reply",
    [_reply("not json"), _reply('{"items": [{}]}'), _reply('{"items": [], "non_item_rows": []}', "max_tokens")],
)
def test_bad_reply_falls_back(client, reply):
    client.messages.create.return_value = reply
    _assert_fallback(extract_text.extract_text_rfq(SOURCE)[0])

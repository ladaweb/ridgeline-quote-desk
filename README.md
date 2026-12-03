# Ridgeline Quote Desk
## Repository
https://github.com/ladaweb/ridgeline-quote-desk
## How to Run
Needs Python 3.10 or later (developed on 3.12).

```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # macOS/Linux: cp .env.example .env
```

Fill in `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL` in `.env`, then:

```
python -m quote_desk.run          # writes outputs/<rfq>.json
python evaluate.py                # scores them, writes evaluation/results.json
pytest -q                         # no network calls
```

Without a key, text RFQs go through a much weaker regex parser and every row it returns is flagged `fallback_parser`.

## Approach
The one decision that matters most: **flag, don't guess.** A line is auto-accepted only if its confidence is at least the threshold and it has no flags. Everything else goes to a person.

### Extraction
- **PDF and Excel:** parsed deterministically. Columns are found by header synonyms, never by cell position.
- **Free-text email:** Claude returns a required JSON shape, validated with Pydantic. Each `as_written` is checked against the source text and flagged `not_in_source` if absent. Changes made later in an email thread are applied and flagged.
- **Photos:** a stub that sends the whole RFQ to review.

### Matching, in order
1. Competitor cross-reference. Close subs, pack-quantity differences and numbers with two targets are flagged.
2. Ridgeline part number.
3. References to earlier orders ("last order") are never matched; they go to a person.
4. Description: every size or spec token (any token with a digit) must appear in the product; candidates are then ranked by text similarity.
5. Otherwise `not_carried`.

A discontinued part is replaced by its `replaced_by` part, flagged and explained in the line's note.

### Model, data and control
- The demo uses Anthropic's Claude API. In production, run Claude in a US region (for example AWS Bedrock, us-east-1) so data stays in the US. That needs a client change in `extract_text.py`, and a check that the chosen model profile does not route outside the US.
- Our price data is never sent to the model, the model is told never to output prices, and the output has no price field. The text of an email RFQ is sent as received.
- Nothing is sent to a customer by this code, and in production nothing goes out without a person approving it.

## Evaluation
`python evaluate.py` compares `rfq_01` to `rfq_03` with their answer keys, line by line number. No other code reads the keys.

| Metric | How it is computed | Result |
|---|---|---|
| `extraction_accuracy` | lines with quantity and unit both right / expected lines | 1.00 |
| `match_precision` | correct part numbers / lines where a part was predicted | 1.00 |
| `match_recall` | correct part numbers / expected lines that have a part | 1.00 |
| `as_written_match_rate` | one text contains the other, ignoring case / expected lines | 1.00 |
| `correct_abstentions` | expected no part and predicted none | 2 of 2 |
| `review_rate` | lines needing review / predicted lines | 0.16 (3 of 19) |
| `auto_accept_precision` | right part number among auto-accepted lines | 1.00 |
| `line_count_mismatches` | RFQs whose line count differs from the key | 0 |

### Threshold: 0.9
| Threshold | 0.5 | 0.6 | 0.7 | 0.8 | 0.85 | 0.9 | 0.95 |
|---|---|---|---|---|---|---|---|
| Lines auto-accepted | 16 | 16 | 16 | 16 | 16 | 16 | 14 |
| Precision | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |

0.9 is the strictest tested value that costs nothing: it auto-accepts the same 16 lines as 0.5, while 0.95 sends two more correct lines to review. This is a cautious choice, not a proven one. With no errors at any value, 19 lines cannot show where precision starts to fall. The matching rules were also built around examples from these files, so expect lower scores on new RFQs. `rfq_04` to `rfq_06` are not scored.

### Growing the labeled set
- Take past RFQs and pair each with the quote actually sent: its part numbers and quantities are the labels.
- Have a specialist check the pairs where the quote differs from the request (substitutions, phone changes).
- Cover each customer and format, especially messy emails and photos.
- Keep a held-out set that is never used to write rules, and re-tune the threshold on a few hundred lines.

## Production
This is the target design. Today the code covers format routing, extraction (photos stubbed), validation, matching and drafting.

```mermaid
flowchart TD
    A[Email inbox] --> B[Intake and format router]
    B --> C[Table extractor: PDF, Excel]
    B --> D[LLM text extractor]
    B --> E[Vision model: stub today]
    C --> F[Schema validation]
    D --> F
    E --> F
    F --> G[Matcher: cross-reference, RL number, description]
    G --> H[Draft with confidence and flags]
    H --> I[Review queue]
    I --> J[Specialist approves]
    J --> K[Pricing and stock from existing systems]
    K --> L[Quote sent by a person]
    I -->|corrections| M[Cross-reference updates and eval set]
    M --> G
```

Every draft passes through the review queue. Auto-accepted lines are pre-approved there, so the specialist concentrates on the flagged ones.

### When extraction fails or a new format appears
- A failing file produces one `extraction_failed` line with the error, and the run continues.
- An unsupported file type or a table with no recognised header fails the same way; it is never silently skipped.
- If the model is unavailable or returns bad JSON, the regex fallback runs and flags its rows. Lines it cannot read can end up only in `non_item_rows`, so check the original.
- For a new format, add header synonyms or an extractor, plus a labeled example.

### Monitoring and alerts
- Any `extraction_failed` or `fallback_parser`: alert at once.
- Review rate, `not_carried` rate and `not_in_source` rate: alert on a clear jump from the weekly baseline.
- Auto-accepted lines that a specialist changes: alert on any, and spot-check a sample.
- API errors, latency, spend and the age of the oldest item in the queue.

### Rough cost and latency per RFQ
These are estimates, not measurements.
- PDF and Excel: no model cost; about a second.
- Text email: one model call, roughly 1 to 2 cents or less on a mid-tier or Opus-class model; a few seconds.
- Photos: a vision call would likely cost a few cents; not built.
- Specialist review time will dominate both cost and turnaround.

### How reviewer corrections improve the system
- A corrected competitor number becomes a cross-reference row with a verification date.
- Repeated description fixes become normalisation rules or synonyms.
- Every corrected line joins the eval set, which is run before any prompt, model or rule change.
- Outcomes by confidence band show whether the threshold should move.

### With two more weeks
- Read photos with a vision model, with every line sent to review at first.
- Send lines with no quantity to review, and treat unrecognised cross-reference notes (such as "check thickness") as uncertain. Today both can be auto-accepted.
- Build a simple review screen that shows the source beside the draft and records corrections.
- Label more past RFQs and add order history, so "same as last order" can be suggested for approval.

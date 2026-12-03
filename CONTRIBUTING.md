# Contributing to Murmur

Murmur is a small attribution system. Changes should keep the demo offline and the eval gate honest.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
make ci
make demo
```

## What a change needs

- Typed Python. New public functions get argument and return annotations.
- A test next to the behavior: intake, classification, a mart total, or a CRM payload.
- If you add a channel or a proper noun, add it to `src/murmur/taxonomy.py` and add labelled rows in `evals/fixtures/buyer_responses.jsonl`. Run `make eval`. The gate is 0.95 accuracy, 0.90 macro-F1, and 0.95 source accuracy.
- Do not teach the classifier a fixture sentence as a special case. Add a pattern or an alias that would also match a paraphrase.
- Warehouse SQL must not read `sim_latent_channel` or `sim_latent_source`. Those columns are the generator's intent, and the test suite rejects them.
- Do not overwrite `utm_source`, `utm_medium`, `utm_campaign`, or `last_touch_channel`. Self-report is additive.
- Keep Halcyon fictional. Do not commit a customer export, a real token, or a filled-in `.env`.

## Classifier change

1. Add the alias or pattern in `src/murmur/classify/rules.py` or the gazetteer.
2. Add at least one labelled line, including a mixed or negated sentence if the rule is about priority.
3. `make eval` and read any miss before changing a threshold.
4. Thresholds live in `evals/thresholds.json`. Lowering one needs a reason in the pull request.

## Mart change

Add a numbered SQL file under `src/murmur/warehouse/sql`. Earlier files are dependencies. Document the grain in the SQL comment and in `docs/data-dictionary.md`. Extend `tests/test_reconciliation.py` if a dollar total should stay fixed.

## Pull requests

Use the template. `make ci` is the check. If the book or the classifier changed, paste the new `make demo` scorecard and say which number moved.

## Reports

Open a bug or feature issue from the templates. Strip emails, phone numbers, and survey tokens before you paste a log.

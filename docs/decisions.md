# Decisions

Short record of choices a hiring engineer will ask about. The README says the same things in fewer words. None of these are hidden in the numbers.

## Rules first, model optional

Buyer answers repeat: the same shows, the same Slacks, the same "a friend at {company} texted me." A gazetteer plus ordered patterns is inspectable and free, and it can be gated in CI. `src/murmur/classify/llm.py` is the door a team will ask for. The mock provider replays the rules decision so the adapter can be tested offline. A live provider that returns a channel outside the taxonomy, or errors, falls back to rules. `python -m murmur.eval` constructs `RulesClassifier` directly so a network and a sampling temperature cannot move the gate.

## A named conversation beats an ad in the same sentence

The survey asks how the buyer heard about the company. The pixel already stored the click. Scoring a named podcast, community, or person above an explicit ad is a product choice, documented in `src/murmur/classify/rules.py` and `docs/dark-social-methodology.md`. It is not a claim about which touch caused revenue.

## Do not overwrite UTM

`last_touch_channel` and the UTM columns stay as the software story. Self-report is a second set of columns and two CRM properties, `Self_Reported_Source__c` and `Dark_Social_Channel__c`. The mismatch only exists if both are kept.

## SQLite for the survey, DuckDB for the ledger

Intake is a small state machine: one invitation, one send, one reminder, one answer. SQLite does that in one file. The reports are scans and pivots. DuckDB attaches the SQLite file and runs the SQL in `src/murmur/warehouse/sql` in filename order. There is no dbt binary. The layer names (`stg_`, `int_`, `mart_`) are the dbt convention so a later move is a copy. The simulator columns `sim_latent_channel` and `sim_latent_source` are not selected by any model. A test rejects them if they appear.

## One reminder, and idempotent intake

A second nudge trains buyers to ignore the question. Dispatch only reminds rows still in status `sent`, then moves them to `reminded`. An `Idempotency-Key` returns the original JSON. A different key after an answer is a 409. A second signup for the same lead returns the existing invitation instead of sending two surveys.

## The phrase bank is also the fixture file

Seeded buyers say lines from `evals/fixtures/buyer_responses.jsonl`. That makes generator QA a wiring check (did we store the label we submitted?) and not a second accuracy test. The honest accuracy number is the 102-row eval. Splitting the two sets is listed under what to build next, because doing it now would change the book without a new labelling program.

## Closed-won flags are a quota, not a coin flip

With a handful of paid deals, a 15% coin flip often lands on zero wins and the comparison looks broken. `src/murmur/crm/seed.py` marks `round(n * design_win_rate)` of the closed responder opportunities as won. The marts never read that rate. They sum `is_won` and `amount_arr`. The README prints those sums.

## Telemetry stays off

FastAPI 0.165 turns OpenTelemetry on by default and calls `get_logger` with positional arguments. opentelemetry-api 1.46 made those arguments keyword-only, which crashes every request. The app passes `telemetry` with tracing, metrics, and logs set to false, and `pyproject.toml` pins `opentelemetry-api` below 1.46. Murmur does not export traces.

## Sandbox filings do not move the book

The survey lab can file an answer on `lead_sandbox`. Every staging model drops `is_sandbox = 1`, so a live demo does not change the seeded totals.

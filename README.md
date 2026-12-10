# Murmur

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB)
![CI](https://github.com/subash-gtm-pm/murmur-dark-social-bot/actions/workflows/ci.yml/badge.svg)
![DuckDB](https://img.shields.io/badge/warehouse-DuckDB-FFF000)
![License](https://img.shields.io/badge/license-MIT-22c55e)

## In plain English

Murmur asks a new buyer one question, "How did you hear about us?", and turns the messy answer into a named source. A marketing or revenue-operations team uses it after someone signs up or books a demo. It matters because the ads dashboard often says "Direct" when the buyer actually heard a podcast, saw a private Slack, or got a text from a colleague, and those hidden sources are attached to real pipeline dollars. The company in the sample book, Halcyon, is fictional. Nothing here is a customer extract.

Built by Subash S.

## The business problem, in GTM terms

B2B buyers decide in places software cannot see: a podcast on a run, a private community such as Pavilion, a DM from someone at a previous company. The session that shows up later is what the CRM stores, usually Direct, Organic, or whatever campaign the last click carried. Finance and marketing then brief the wrong channel.

Murmur is the ledger that keeps both stories. It sends one short survey, normalizes the free text, and joins it to the lead and the opportunity without overwriting UTM fields. The output a go-to-market team would read is the mismatch: software said Direct, the buyer said a podcast, and here is the closed-won ARR and the open pipeline on each side.

It is not an incrementality model. A buyer naming Pavilion does not prove Pavilion caused the deal. It proves the buyer named Pavilion and the pixel did not.

## What this demonstrates

Only the work that is actually in the repo:

| Role | What you can see |
| --- | --- |
| GTM Engineer | The post-signup motion, the channel taxonomy, CRM properties `Self_Reported_Source__c` and `Dark_Social_Channel__c`, and a readout a marketing leader can scan |
| Data Engineer | Idempotent intake, a SQLite operational store, and DuckDB models in `src/murmur/warehouse/sql` with an explicit grain |
| Data Analyst | Response rate, a software-versus-buyer matrix, win rate, ACV, and source rankings, with the thin samples called out |
| Data Scientist | A labelled fixture set, macro-F1, and a written classification policy. There is no fitted model |
| AI Engineer | An optional OpenAI, Anthropic, or Ollama adapter that must return a channel inside the taxonomy and falls back to rules. The published score is the rules model, not a live LLM |

## How it works

```mermaid
flowchart LR
  subgraph surfaces [Survey surfaces]
    Web[Web embed]
    Email[Signed email link]
    Slack[Slack payload]
  end
  API["src/murmur/api.py"]
  Svc["src/murmur/survey/service.py"]
  Rules["src/murmur/classify/rules.py"]
  LLM["src/murmur/classify/llm.py"]
  SQL[(data/murmur.sqlite)]
  Duck["src/murmur/warehouse/sql"]
  CRM["src/murmur/crm/writeback.py"]
  UI[streamlit_app/app.py]
  Web --> API
  Email --> API
  Slack --> API
  API --> Svc
  Svc --> Rules
  Rules -. fallback .-> LLM
  Svc --> SQL
  SQL --> Duck
  Duck --> UI
  SQL --> CRM
```

A signup or a booked demo walks through these files:

1. The product posts to `POST /v1/events` in `src/murmur/api.py`. The handler checks `X-Murmur-Webhook-Secret` and calls `SurveyService.ingest_event` in `src/murmur/survey/service.py`.
2. The service signs an invitation with `src/murmur/signing.py` and stores it in SQLite (`src/murmur/db.py`) as `scheduled`. The send waits `MURMUR_SURVEY_DELAY_SECONDS`. The demo uses 0.
3. `POST /v1/jobs/dispatch` calls `dispatch_due`. Due rows become `sent` and a delivery row is written. The body is the email copy or the Slack JSON from `slack_payload`. This demo stores that payload. It does not transmit it.
4. The buyer opens `GET /s/{token}` (`src/murmur/pages.py`) or submits the Slack interaction. `scrub` in `src/murmur/pii.py` removes emails and phone numbers before classification. Names and employers stay, because "a VP at Notion" is the signal.
5. `RulesClassifier` in `src/murmur/classify/rules.py` maps the text to a channel, a specific source, a confidence, and a scrubbed quote. If `MURMUR_CLASSIFIER=llm`, `src/murmur/classify/llm.py` may run first and falls back to the same rules on any failure.
6. One answer is kept. A retried `Idempotency-Key` returns the original body. A second different answer is a 409. Non-responders get one reminder, then the status is `reminded` so dispatch cannot nag again.
7. `src/murmur/warehouse/runner.py` runs the SQL files in order and builds DuckDB marts. `int_lead_attribution` is one row per lead, with software last-touch and the buyer answer side by side. UTM columns are not updated.
8. `src/murmur/crm/writeback.py` logs `Self_Reported_Source__c` and `Dark_Social_Channel__c`. The default provider is `mock`. HubSpot or Salesforce is called only when a token is set.
9. `streamlit_app/app.py` reads the marts: survey lab, mismatch matrix, economics, sources, and the eval scorecard.

`python -m murmur.demo` (`src/murmur/demo.py`) runs the eval, builds the synthetic book in `src/murmur/crm/seed.py`, rebuilds the marts, and writes the mock CRM log. `src/murmur/reporting.py` formats the numbers the Results section quotes.

## Data

All of it is synthetic. `src/murmur/crm/seed.py` builds 220 fictional accounts for a seller called Halcyon. Company names are a prefix plus a suffix. People use `@example.test`. The seed is 11, so the same book comes back every run.

How a row is made:

- Software last-touch is drawn from a mix that looks like a B2B CRM: a lot of Direct and Organic, plus paid and outbound.
- A second, hidden draw picks what the buyer will say. Direct and organic leads are usually a podcast, a community, or a peer. Paid leads usually stay paid. The buyer then "says" a sentence from `evals/fixtures/buyer_responses.jsonl`.
- Closed-won flags are assigned to hit a design win rate, instead of flipping a coin that often produces zero paid wins. The marts do not read that design rate. They sum `is_won` and `amount_arr`.
- About 84% of leads get one opportunity. Amounts scale a channel base by segment and a small jitter, then round to the nearest hundred dollars.

Main tables, all in `data/murmur.sqlite`. The dictionary is `docs/data-dictionary.md`.

| Table | What a row is | Fields that matter |
| --- | --- | --- |
| `crm_leads` | One person who signed up or booked | `last_touch_channel`, `utm_source`, `utm_medium`, `utm_campaign` |
| `crm_opportunities` | One deal | `amount_arr`, `stage`, `is_won`, `is_closed` |
| `survey_invitations` | One survey | `status` (`scheduled`, `sent`, `reminded`, `responded`), `medium` |
| `survey_responses` | The typed answer | `raw_text`, `scrubbed_text` |
| `classifications` | The normalized answer | `channel_group`, `specific_source`, `confidence`, `verbatim_quote` |

`sim_latent_channel` on the lead is the generator's intent. No mart selects it. It exists so a test can check that the stored classification matches the sentence that was submitted.

Realistic: messy wording, a Direct-heavy software mix, one reminder, non-responders excluded from win rate, and both attributions kept. Simplified: one opportunity per lead, answers drawn from the labelled phrase list, no real email or Slack delivery, and a quota of wins rather than a live sales process. The sandbox lead (`is_sandbox = 1`) is for the survey lab and is dropped from every mart.

## Run it in 5 minutes

These commands were run in a clean virtualenv on this repo. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,dashboard]"
python -m murmur.demo
```

`python -m murmur.demo` is offline. It deletes `data/murmur.sqlite` and `data/warehouse.duckdb`, scores the fixture set, builds the book, and prints the Results numbers. Stop Streamlit first if it has the warehouse open.

Then, in two terminals:

```bash
python -m uvicorn murmur.api:app --host 0.0.0.0 --port 4317
python -m streamlit run streamlit_app/app.py --server.port 4318 --server.address 0.0.0.0 --server.headless true
```

Open http://127.0.0.1:4318 and paste `heard your CEO on Lenny's podcast` in Survey lab. The sandbox form is http://127.0.0.1:4317/preview.

The same install, then the CI checks:

```bash
ruff check .
ruff format --check .
pytest
python -m murmur.eval
```

`make install`, `make demo`, `make api`, and `make dashboard` call those same commands.

## Results

Only figures `python -m murmur.demo` and `python -m murmur.eval` print for seed 11. Dollars are rounded to the nearest dollar, the same way the demo prints them. Cohorts are responders who have an opportunity. Open pipeline is not revenue.

From `python -m murmur.demo`:

| Measure | Value |
| --- | --- |
| Accounts / opportunities | 220 / 175 |
| Surveys sent / responded | 220 / 125 |
| Response rate | 56.8% (125 / 220) |
| Reminders | 115 |
| Dark social | 64 opportunities, 17 won of 46 closed, win rate 37.0%, won ARR $680,200, open pipeline $658,300, ACV $40,012 |
| Paid | 20 opportunities, 2 won of 18 closed, win rate 11.1%, won ARR $49,100, open pipeline $18,600, ACV $24,550 |
| Outbound | 6 opportunities, 1 won of 5 closed, win rate 20.0%, won ARR $34,700, open pipeline $28,400, ACV $34,700 |
| Software Direct or Organic, buyer dark social | 36 opportunities, closed-won $337,100, open pipeline $379,000 |
| Software paid won ARR on those same responder deals | $136,800 |
| Top sources by influenced ARR | peer at Stripe won $156,200 and open $105,600; Lenny's Podcast won $65,800 and open $132,800; peer at Notion won $0 and open $177,000; Pavilion won $31,000 and open $59,600 |
| Generator QA | 125 / 125 seeded answers stored as their phrase-bank label |
| Mock CRM write-backs | 125 |

From `python -m murmur.eval`:

| Measure | Value |
| --- | --- |
| Labelled answers | 102 |
| Accuracy / macro-F1 / source accuracy | 1.000 / 1.000 / 1.000 |
| Gate in `evals/thresholds.json` | 0.95 accuracy, 0.90 macro-F1, 0.95 source accuracy. The command exits 0 |

Outbound is one win out of five closed responder opportunities. Paid is 20 opportunities. Do not brief either rate as a benchmark. Generator QA is 125/125 because the seeded sentences are copied from the fixture file. It is not a second accuracy test. The accuracy number is the 102-row eval.

Partner and "other" also print in the demo (partner won ARR $22,100 on 4 opportunities; other won ARR $0 on 10). They are in the same command's output.

## Design decisions and tradeoffs

- Rules before a model, so the score can be gated without a network. The tradeoff is brittleness on wording the gazetteer has not seen. Details: `docs/decisions.md`.
- A named podcast, community, or person outranks an ad in the same sentence, because the pixel already kept the ad. The tradeoff is under-counting paid when the buyer mentions both.
- UTM is never overwritten. The tradeoff is two columns to explain, which is the point of the mismatch view.
- One reminder. The tradeoff is a lower response rate than a drip, and less annoyance.
- Wins in the synthetic book are a quota, not a coin flip, so a small paid cohort is not accidentally all losses. The tradeoff is that the win rate is close to the design rate by construction. The dollars are still the sum of the rows.
- Phrase bank and eval set are the same file. The tradeoff is an honest wiring check and no claim about unseen buyers.

## Limitations

- Halcyon is not a company and the dollars are not a tenant's.
- Non-responders are in the funnel and out of the win-rate math. The people who answer are not a random sample.
- There is no causal estimate and no multi-touch model.
- Email and Slack are stored payloads, not deliveries.
- The rate limiter is in memory, per process.
- The classifier has no human review queue.
- Outbound's win rate is one deal.

## What I'd build next

- A labelling set that is not also the phrase bank, so the gate measures wording the rules were not written against.
- Real email and Slack delivery, and a queue for the reminder job.
- A review queue under a confidence of about 0.6, showing the quote and the winning rule.
- A third column for a sales rep's override, still without deleting UTM or the buyer's words.
- Redis for the rate limit before more than one API worker.

## Glossary

| Term | In this repo |
| --- | --- |
| Dark social | Word of mouth the pixel usually misses: podcast, private community, peer text, organic LinkedIn, event, newsletter, YouTube, analyst mention |
| Last touch | The channel software stored on the lead (`last_touch_channel`), often the last click |
| UTM | `utm_source`, `utm_medium`, `utm_campaign`. Campaign tags. Murmur does not change them |
| ARR | Annual contract value on the opportunity (`amount_arr`) |
| ACV | Average `amount_arr` on closed-won deals in a cohort |
| Won ARR | Sum of `amount_arr` where the deal is closed won |
| Open pipeline | Sum of `amount_arr` on deals that are not closed. Not revenue |
| Influenced ARR | Won ARR plus open pipeline. Always shown beside won ARR so pipeline is not briefed as bookings |
| Win rate | Closed-won deals divided by closed deals. Open deals are excluded |
| Macro-F1 | The average of each channel's F1 score on the labelled file. One rare channel counts as much as a common one |
| Idempotency key | A header the caller sends so a retried webhook does not create a second survey or a second answer |
| Sandbox | The lab lead. Stored, classified, and excluded from the marts |

## Configuration notes

The four jobs, in one line: send one survey, normalize the text, join it without touching UTM, and publish the mismatch. A buyer saying "Pavilion" does not prove Pavilion caused the deal.

## Results detail

The same seed-11 print is in [Results](#results). This table is the cohort view `python -m murmur.demo` rounds to the nearest dollar.

Figures below are the seed-11 Halcyon book printed by `make demo` on 2026-12-01. Dollars are rounded to the nearest dollar, the same way the demo prints them. Cohorts are **responders who have an opportunity**. Open pipeline is not revenue.

| Measure | Value |
| --- | --- |
| Accounts / opportunities | 220 / 175 |
| Surveys sent / responded | 220 / 125 |
| Response rate | 56.8% (125 / 220) |
| Reminders | 115, one per invitation |
| Rules eval, 102 labelled answers | accuracy 1.000, macro-F1 1.000, source accuracy 1.000 |
| Eval gate | 0.95 accuracy, 0.90 macro-F1, 0.95 source accuracy. PASS |

Self-reported cohorts:

| Family | Opportunities | Closed-won | Closed | Win rate | Won ARR | Open pipeline | ACV |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Dark social | 64 | 17 | 46 | 37.0% | $680,200 | $658,300 | $40,012 |
| Paid | 20 | 2 | 18 | 11.1% | $49,100 | $18,600 | $24,550 |
| Outbound | 6 | 1 | 5 | 20.0% | $34,700 | $28,400 | $34,700 |

On the same responder deals, software still books **$337,100** of closed-won ARR as Direct or Organic. Buyers named a dark-social source on all of that won ARR (36 opportunities, plus $379,000 of open pipeline). Software's paid family on those same deals is **$136,800** won ARR. Buyers themselves only claimed **$49,100**.

Highest dark-social sources by influenced ARR (closed-won + open pipeline):

| Source | Channel | Won ARR | Open pipeline |
| --- | --- | ---: | ---: |
| peer at Stripe | peer referral | $156,200 | $105,600 |
| Lenny's Podcast | podcast | $65,800 | $132,800 |
| peer at Notion | peer referral | $0 | $177,000 |
| Pavilion | private community | $31,000 | $59,600 |

Outbound is a thin responder sample (6 opportunities). The rate is real for this book and too small to brief as a benchmark. The paid sample is 20 opportunities. Read `docs/dark-social-methodology.md` before quoting either rate outside the demo.

Generator QA recovered the phrase-bank label on 125 / 125 seeded answers. That is a wiring check. The seeded sentences are drawn from the labelled fixture file, so it is not a second accuracy test. The accuracy number is the 102-row eval. The file walkthrough is in [How it works](#how-it-works).

## Docker

From a machine with a Docker daemon:

```bash
docker compose up --build
```

The container runs `make demo` equivalent on boot (`python -m murmur.serve`), then binds 4317 and 4318.

## Configuration

Copy `.env.example` to `.env`. Existing environment variables win over the file. Defaults are enough for the demo.

| Variable | Default | Role |
| --- | --- | --- |
| `MURMUR_DATA_DIR` | `data` | SQLite, DuckDB, eval report, results |
| `MURMUR_SIGNING_SECRET` | `dev-only-change-me` | HMAC for survey links |
| `MURMUR_WEBHOOK_SECRET` | `dev-webhook-secret` | Intake, dispatch, write-back |
| `MURMUR_PUBLIC_BASE_URL` | `http://127.0.0.1:4317` | Links inside emails and Slack |
| `MURMUR_DASHBOARD_URL` | `http://127.0.0.1:4318` | Link from the API home page |
| `MURMUR_SURVEY_DELAY_SECONDS` | `0` | Wait before the first send |
| `MURMUR_REMINDER_DELAY_SECONDS` | `259200` | One reminder, three days later |
| `MURMUR_CLASSIFIER` | `rules` | `rules` or `llm` |
| `MURMUR_LLM_PROVIDER` | `mock` | `mock`, `openai`, `anthropic`, `ollama` |
| `MURMUR_OPENAI_API_KEY` / `MURMUR_OPENAI_MODEL` | empty / `gpt-4o-mini` | Used only when provider is openai |
| `MURMUR_ANTHROPIC_API_KEY` / `MURMUR_ANTHROPIC_MODEL` | empty / `claude-sonnet-4-5` | Used only when provider is anthropic |
| `MURMUR_OLLAMA_BASE_URL` / `MURMUR_OLLAMA_MODEL` | localhost / `llama3.1` | Used only when provider is ollama |
| `MURMUR_CRM_PROVIDER` | `mock` | `mock`, `hubspot`, `salesforce` |
| `MURMUR_HUBSPOT_TOKEN` / `MURMUR_HUBSPOT_BASE_URL` | empty / HubSpot API | Real push only with a token |
| `MURMUR_SALESFORCE_INSTANCE_URL` / `MURMUR_SALESFORCE_TOKEN` | empty | Real push only with both |
| `MURMUR_RATE_LIMIT_PER_MINUTE` | `60` | Per caller IP, in process |
| `MURMUR_PUBLIC_CLASSIFY` | `true` | Open classify for the lab. A real LLM still requires the webhook secret |
| `MURMUR_CORS_ORIGINS` | `*` | Embed origins |
| `MURMUR_DEMO_SEED` | `11` | Book seed |

The eval gate always scores the rules classifier, even if `MURMUR_CLASSIFIER=llm`.

## Project tree

```text
src/murmur/
  api.py                 FastAPI surfaces
  classify/              rules, optional LLM adapter
  crm/seed.py            synthetic Halcyon book
  crm/writeback.py       mock, HubSpot, Salesforce
  survey/service.py      delay, one reminder, idempotency
  warehouse/sql/         stg_, int_, mart_ models
  eval/                  fixture gate
  demo.py                make demo
streamlit_app/app.py     desk
evals/fixtures/          labelled buyer answers
evals/thresholds.json    CI gate
tests/                   intake, eval, marts, write-back
docs/                    architecture, dictionary, runbook, methodology, build guide
.github/workflows/ci.yml ruff, pytest, eval gate
```

## Tests

```bash
make ci
```

That is what GitHub Actions runs: `ruff check`, `ruff format --check`, `pytest`, and `python -m murmur.eval`.

| Test | What it locks |
| --- | --- |
| `test_survey_api.py` | Intake, idempotency replay, PII split, delay, a single reminder, Slack, rate limit, the embed script |
| `test_pii_and_classifier.py` | The three brief examples, negation, every gazetteer alias |
| `test_metrics_and_eval.py` | Macro-F1 arithmetic and the fixture gate |
| `test_reconciliation.py` | A 6-lead hand book with exact ARR, the seed-11 book, CRM property names |

`make eval` prints accuracy, macro-F1, and source accuracy and exits non-zero if the gate fails.

## Troubleshooting / FAQ

**`make demo` says the warehouse is locked.** Stop the dashboard. DuckDB holds the file while Streamlit has it open. Then run `make demo` again.

**The sandbox survey already says "Got it."** `POST /preview/reset` with no body, or use "File on the sandbox lead" in the desk, which resets that lead. Sandbox rows never enter the marts.

**Can I point this at a real HubSpot portal?** Set `MURMUR_CRM_PROVIDER=hubspot` and `MURMUR_HUBSPOT_TOKEN`. The adapter PATCHes `Self_Reported_Source__c` and `Dark_Social_Channel__c` on the contact id you stored as `lead_id`. Without a token it logs `mock_fallback` and does not pretend the push happened. Do not load a real CRM extract into this demo database.

**Does the LLM improve the score?** The published score is the rules model on the fixture file. `mock` replays those rules so the adapter can be tested offline. OpenAI, Anthropic, and Ollama run only when selected and fall back to rules on any error. They are not in the gate.

**Why is generator QA perfect?** Seeded buyers speak lines from `evals/fixtures/buyer_responses.jsonl`. Recovery checks that the submit path stored the label. It is not evidence about unseen buyers.

**Why is outbound's win rate 20%?** One win out of five closed responder opportunities. The README prints it because it is what the book measured, and the sample is too small to travel.

**A survey link returns "not valid."** The HMAC secret changed after the invitation was signed, or the token was truncated.

## Roadmap

- Move the rate limit and the reminder job to a queue. The process-local limiter is the contract, not the production deployment.
- Deliver email and Slack for real. The demo stores the payload it would have sent.
- A review queue for confidence under 0.6, with the verbatim quote and the top rule.
- A labelling set that is not also the phrase bank, so the gate measures unseen wording.
- Keep UTM, self-report, and a rep's override as three columns. This version stores the first two.

## Docs

- [Decisions](docs/decisions.md)
- [Architecture](docs/architecture.md)
- [Data dictionary](docs/data-dictionary.md)
- [Runbook](docs/runbook.md)
- [Dark social methodology](docs/dark-social-methodology.md)
- [Build guide](docs/BUILD_GUIDE.md)

## License

MIT. Copyright 2026 Subash S.

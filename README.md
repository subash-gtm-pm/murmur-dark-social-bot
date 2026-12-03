# Murmur

![Python](https://img.shields.io/badge/python-3.11%2B-3776AB)
![CI](https://github.com/subash-gtm-pm/murmur-dark-social-bot/actions/workflows/ci.yml/badge.svg)
![DuckDB](https://img.shields.io/badge/warehouse-DuckDB-FFF000)
![License](https://img.shields.io/badge/license-MIT-22c55e)

Murmur measures the pipeline your ads platform files under Direct.

B2B buyers hear about a product on a podcast, in a private Slack, or from a person who texted them. The click that arrives later is what the CRM stores. Murmur asks the question after signup or after a demo, turns the messy answer into a channel and a source, and puts that next to the opportunity so finance can see both stories.

This repository is the system: a survey API, a rules classifier with an optional LLM adapter, a synthetic CRM book, DuckDB marts, a mock HubSpot/Salesforce write-back, and a Streamlit desk. Halcyon, the seller in the book, is fictional. Nothing here is a customer extract.

Built by Subash S as a GTM engineering portfolio project.

## Pitch

Marketing reports last-touch. Buyers report the conversation that actually started the deal. Those two ledgers disagree, and the disagreement is where podcasts, communities, and peer referrals hide.

Murmur does four jobs:

1. Send one short survey after signup or a booked demo, on the web, by signed email link, or as a Slack payload. Nudge non-responders once.
2. Normalize free text (`heard your CEO on Lenny's podcast`) into `channel_group`, `specific_source`, `confidence`, and a scrubbed `verbatim_quote`.
3. Join the answer to the lead and the opportunity without overwriting UTM fields.
4. Publish the mismatch: software channel versus buyer channel, with won ARR, open pipeline, win rate, and ACV.

It is an attribution ledger, not an incrementality model. A buyer saying "Pavilion" does not prove Pavilion caused the deal. It proves the buyer named Pavilion and the pixel did not.

## Results at a glance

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

Generator QA recovered the phrase-bank label on 125 / 125 seeded answers. That is a wiring check. The seeded sentences are drawn from the labelled fixture file, so it is not a second accuracy test. The accuracy number is the 102-row eval.

## Architecture

```mermaid
flowchart LR
  subgraph surfaces [Survey surfaces]
    Web[Web embed]
    Email[Signed email link]
    Slack[Slack payload]
  end
  API[FastAPI intake]
  Rules[Rules classifier]
  LLM[Optional LLM adapter]
  SQL[(SQLite OLTP)]
  Duck[(DuckDB marts)]
  CRM[CRM write-back]
  UI[Streamlit desk]
  Web --> API
  Email --> API
  Slack --> API
  API --> Rules
  Rules -. fallback .-> LLM
  API --> SQL
  SQL --> Duck
  Duck --> UI
  SQL --> CRM
```

```mermaid
sequenceDiagram
  participant App as Product
  participant API as Murmur
  participant Buyer
  participant Marts as DuckDB
  participant CRM as CRM adapter
  App->>API: POST /v1/events signup or demo_booked
  Note over API: Wait MURMUR_SURVEY_DELAY_SECONDS
  API->>API: dispatch sends the survey
  API->>Buyer: embed, email link, or Slack payload
  alt no answer yet
    API->>Buyer: one reminder after MURMUR_REMINDER_DELAY_SECONDS
  end
  Buyer->>API: free-text answer
  API->>API: scrub, classify, store
  API->>Marts: rebuild stg / int / mart models
  API->>CRM: Self_Reported_Source__c and Dark_Social_Channel__c
```

The operational database is SQLite. The marts are SQL files in `src/murmur/warehouse/sql`, run in filename order. They are dbt-shaped (`stg_`, `int_`, `mart_`) and do not need a dbt process. UTM columns are never updated. Self-report is a second set of columns.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
make install
make demo
make api          # http://127.0.0.1:4317
make dashboard    # http://127.0.0.1:4318
```

`make demo` is offline. It wipes `data/`, scores the fixture set, builds the 220-account book, rebuilds the warehouse, and logs 125 mock CRM write-backs.

Open the sandbox survey at [http://127.0.0.1:4317/preview](http://127.0.0.1:4317/preview). The desk is [http://127.0.0.1:4318](http://127.0.0.1:4318). Paste `heard your CEO on Lenny's podcast` in Survey lab.

Docker, from a machine with a Docker daemon:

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

- [Architecture](docs/architecture.md)
- [Data dictionary](docs/data-dictionary.md)
- [Runbook](docs/runbook.md)
- [Dark social methodology](docs/dark-social-methodology.md)
- [Build guide](docs/BUILD_GUIDE.md)

## License

MIT. Copyright 2026 Subash S.

# Architecture

The README section "How it works" names the same files in the order a request moves. This page is the grain, the state machine, and why there are two databases. Numbers in the README are the seed-11 print from `python -m murmur.demo`, not a second calculation.

Murmur is one Python process family with two storage engines.

| Piece | Role | Lives in |
| --- | --- | --- |
| FastAPI app | Webhooks, survey pages, Slack, classify, write-back | `src/murmur/api.py` |
| Survey service | State machine, signing, idempotency | `src/murmur/survey/service.py` |
| Rules classifier | Deterministic taxonomy | `src/murmur/classify/rules.py` |
| LLM adapter | Optional, mock by default | `src/murmur/classify/llm.py` |
| SQLite | CRM extract, invitations, answers, write-back log | `data/murmur.sqlite` |
| SQL models | Staging, intermediate, marts | `src/murmur/warehouse/sql` |
| DuckDB | The marts the desk reads | `data/warehouse.duckdb` |
| Streamlit | Survey lab and the four reports | `streamlit_app/app.py` |

## Why two databases

Survey intake is a small transactional workflow: create an invitation, send it once, remind once, store one answer. SQLite does that with a single file and a real lock. The reports are scans and pivots over a few hundred rows joined to opportunities. DuckDB runs those SQL files directly and can `ATTACH` the SQLite file, so there is no export step to get wrong.

The split also enforces a rule. The marts are the only numbers the desk shows. They are rebuilt from SQL. A notebook cannot quietly add the simulator's intent column.

## State machine

```text
scheduled --dispatch, delay elapsed--> sent --reminder delay, still open--> reminded
   \                                      \                                    \
    \---------------------- answer lands -------------------------------------> responded
```

- `scheduled_at = event time + MURMUR_SURVEY_DELAY_SECONDS`.
- Dispatch selects `status = scheduled AND scheduled_at <= now`.
- The reminder selects `status = sent AND reminded_at IS NULL AND sent_at <= now - reminder delay`.
- A second dispatch does not insert a second reminder. The status is no longer `sent`.
- A second answer without the original idempotency key returns 409.
- The same idempotency key returns the original JSON and sets `replayed: true`.

One lead, one invitation. A repeated signup webhook returns the existing row with `deduped: true`.

## Classification

The rules model scores hits and keeps the highest score. Named shows, communities, newsletters, events, review sites, analysts, and creators outrank a peer with a company, which outranks an explicit ad, which outranks outbound or partner language. A negation in the two words in front of a cue drops that cue, so "not a podcast person, I googled you" stays organic search.

The optional LLM adapter returns the same dataclass. `mock` copies the rules decision and labels the method `llm_mock`. A real provider that errors, times out, or names a channel outside the taxonomy falls back to rules with method `rules_fallback`. The eval gate does not call the adapter.

## Warehouse grain

`int_lead_attribution` is one row per lead. An opportunity join keeps the largest amount if a lead ever has two. The demo book has at most one. Responder economics filter to rows with a self-reported channel and an opportunity, so non-responders affect the funnel and not the win rate.

`hidden_dark_social` is 1 when the buyer family is dark social and the software channel is `direct` or `organic_search`.

Sandbox leads (`is_sandbox = 1`) are dropped in every staging model. The survey lab files there so a live demo does not move the seeded totals.

## Write-back

The adapter writes two properties and does not write UTM fields:

- `Self_Reported_Source__c` = specific source
- `Dark_Social_Channel__c` = channel group

`mock` inserts a row in `crm_writebacks`. HubSpot and Salesforce issue an HTTP PATCH only when their credentials are set. A selected provider with no credential is stored as `mock_fallback`.

## Processes

`make api` serves FastAPI on port 4317. `make dashboard` serves Streamlit on 4318. They share the data directory and do not share a process. Rebuild the warehouse only while the dashboard is stopped, or DuckDB will report a lock.

`make serve` runs the demo and then both servers. That is also the container command.

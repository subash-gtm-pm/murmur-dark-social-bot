# Runbook

Murmur in the demo is two local processes and two files under `data/`. This page is how to run them, how to schedule the reminder, and what to do when a number looks wrong.

## Start

```bash
make install
make demo
make api          # 0.0.0.0:4317
make dashboard    # 0.0.0.0:4318
```

Health check:

```bash
curl -s http://127.0.0.1:4317/health
```

Expect `"status": "ok"` and `"crm": "mock"`.

The desk reads `data/warehouse.duckdb`. If the file is missing it tells the operator to run `make demo`. It does not build the book itself.

## Dispatch

Something outside the request must call dispatch. In the demo, `build_book` calls it with a frozen clock. In a deployment, run it on a schedule:

```bash
curl -s -X POST http://127.0.0.1:4317/v1/jobs/dispatch \
  -H "X-Murmur-Webhook-Secret: $MURMUR_WEBHOOK_SECRET"
```

Every minute is enough. The call is safe to repeat. Invitations whose delay has not elapsed stay `scheduled`. Invitations already reminded are skipped.

## A signup

```bash
curl -s -X POST http://127.0.0.1:4317/v1/events \
  -H "Content-Type: application/json" \
  -H "X-Murmur-Webhook-Secret: $MURMUR_WEBHOOK_SECRET" \
  -H "Idempotency-Key: signup-lead_0042" \
  -d '{"event_type":"signup","lead_id":"lead_0042","medium":"email"}'
```

The lead must already exist in `crm_leads`. Unknown leads return 404. Replay of the idempotency key returns the same invitation.

Send the `survey_url` from the response, or render `slack_payload` if `medium` is `slack`.

## Rebuild marts

```bash
# stop the dashboard first
python -c "from murmur.config import load_settings; from murmur.warehouse.runner import rebuild_warehouse; rebuild_warehouse(load_settings())"
```

Then write back:

```bash
curl -s -X POST http://127.0.0.1:4317/v1/crm/writeback \
  -H "X-Murmur-Webhook-Secret: $MURMUR_WEBHOOK_SECRET"
```

## Failure modes

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| DuckDB lock error | Streamlit has the warehouse open | Stop `make dashboard`, rebuild, start it again |
| 401 on `/v1/events` | Webhook header missing or secret empty | Send `X-Murmur-Webhook-Secret`. An empty secret is rejected on purpose |
| 403 on a survey link | Secret rotated, or the token was edited | Issue a new invitation. Do not accept unsigned ids |
| 409 on submit | The invitation already has an answer | Replay the original `Idempotency-Key` if this was a retry. Otherwise leave the first answer |
| 429 | More than `MURMUR_RATE_LIMIT_PER_MINUTE` posts from one IP | Wait, or raise the limit. The limiter is per process |
| Eval gate fails in CI | A rule change dropped a labelled class | Read the miss list. Fix the rule or the label. Do not lower the threshold to go green |
| Write-back status `mock_fallback` | Provider is hubspot or salesforce but the token is empty | Set the token, or set the provider back to `mock` |
| Classify feels random | `MURMUR_CLASSIFIER=llm` and a live model | The gate still scores rules. Set the classifier to `rules` to match the published numbers |
| Dashboard is empty | `make demo` has not been run in this data dir | `make demo` |

## Credentials

| System | Required for the demo | Required for a real push |
| --- | --- | --- |
| None | Yes | |
| `MURMUR_OPENAI_API_KEY` | No | Only if provider is openai |
| `MURMUR_ANTHROPIC_API_KEY` | No | Only if provider is anthropic |
| Ollama on `MURMUR_OLLAMA_BASE_URL` | No | Only if provider is ollama |
| `MURMUR_HUBSPOT_TOKEN` | No | Only if provider is hubspot |
| Salesforce instance URL and token | No | Only if provider is salesforce |

The demo never calls those hosts. Tests stub HTTP with an in-process opener.

## Backups

Copy `data/murmur.sqlite` and `data/warehouse.duckdb` together. The warehouse can be rebuilt from SQLite. SQLite cannot be rebuilt from the warehouse, because raw text and tokens are not staged.

## Synthetic data

If a number in the desk is being quoted, confirm the banner still says the Halcyon book is synthetic. `data/results.json` records `synthetic: true` and the seed. Do not point `MURMUR_DATA_DIR` at a folder that holds a production extract and then run `make demo`. Demo deletes the SQLite file in that directory.

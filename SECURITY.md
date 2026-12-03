# Security

Murmur stores free-text answers next to CRM identifiers. Treat the signing secret, the webhook secret, and any CRM or model token as credentials.

## Supported use

Version 1.0.0 is a local and demo system. The defaults run offline with a mock CRM. A deployment that receives real buyer answers needs the changes below before it is exposed.

## Report a vulnerability

Open a private report to the maintainer rather than a public issue. Include the version, the route, and a scrubbed request. Do not include real buyer text, emails, or tokens. You should get an acknowledgement within a week.

## What the code already does

- Survey links are HMAC-SHA256 capability tokens. The invitation id alone is not accepted.
- `POST /v1/events`, `POST /v1/jobs/dispatch`, `POST /v1/crm/writeback`, and Slack payload creation require `X-Murmur-Webhook-Secret`. An empty secret is rejected.
- Email addresses, phone numbers, SSN-shaped numbers, and long card numbers are replaced before classification and before the verbatim quote is stored. The raw answer remains in SQLite so an operator can audit a scrub. Do not ship that file.
- `POST /v1/classify` is open when the classifier is rules or the mock LLM, and rate limited. If the provider is OpenAI, Anthropic, or Ollama, the route requires the webhook secret so the process cannot be used as an open model proxy.
- Idempotency keys stop a retried webhook from creating a second invitation or a second answer.
- The reminder job sends one nudge. It does not loop.
- Logs should stay at info and should not include the answer body. The demo prints classifications to stdout on purpose. A production process should not.

## What you must set before real traffic

| Item | Why |
| --- | --- |
| `MURMUR_SIGNING_SECRET` | Anyone who can read the dev default can forge a survey link |
| `MURMUR_WEBHOOK_SECRET` | The dev default accepts events from anyone who can reach the port |
| `MURMUR_CORS_ORIGINS` | `*` is for the embed demo |
| `MURMUR_PUBLIC_CLASSIFY` | Set `false` if the classify route should not be public |
| CRM tokens | Scope them to the custom properties this adapter writes |
| Rate limit | The limiter is in-process. Put it in a shared store before you run more than one worker |

## Data we do not want

Do not commit `.env`, `data/*.sqlite`, or `data/*.duckdb`. Do not load a production CRM export into the seed path. The synthetic book is labelled Halcyon and uses `@example.test` addresses so it cannot be mistaken for a tenant.

## Dependencies

Runtime dependencies are pinned loosely in `pyproject.toml` (FastAPI, DuckDB, Pydantic, Streamlit). Review them when you deploy. The demo does not phone home.

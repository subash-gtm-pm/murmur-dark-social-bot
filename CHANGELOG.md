# Changelog

## 1.0.0 - 2026-12-03

First complete slice of Murmur.

- Survey intake for signup and demo-booked events, with a configurable delay, one reminder, idempotency keys, rate limiting, and PII scrubbing.
- Web embed, signed email page, and Slack payload plus interaction parser.
- Rules classifier for the dark-social taxonomy, plus an offline mock LLM adapter and optional OpenAI, Anthropic, and Ollama calls.
- Labelled fixture eval with accuracy, macro-F1, and source-accuracy gates.
- Synthetic Halcyon CRM, DuckDB `stg_` / `int_` / `mart_` models, and a mock CRM write-back for `Self_Reported_Source__c` and `Dark_Social_Channel__c`.
- Streamlit desk: survey lab, mismatch matrix, economics, sources, eval scorecard.
- `make demo` runs the slice offline. GitHub Actions runs ruff, pytest, and the eval gate.

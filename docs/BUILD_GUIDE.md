# Build guide

This is the order Murmur was built in, and the reason for each decision. You can reproduce it from an empty directory. The commands assume you are at the repository root and using Python 3.11 or newer.

The product question came first: after a demo, a buyer types "heard your CEO on Lenny's podcast" and the CRM still says Direct. Everything else is in service of putting a dollar figure next to that sentence without pretending the dollar is causal.

## 1. Name the system and refuse a tutorial shape

The project is Murmur. The fictional seller inside the data is Halcyon, so the product name and the CRM tenant are not the same thing. Halcyon is labelled synthetic in the desk, the API health payload, the demo output, and `results.json`.

The shape is a small production system, not a notebook:

- an API a product app can call
- a classifier with a test gate
- a warehouse with a grain
- a desk an operator can click

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,dashboard]"
```

`pyproject.toml` is the only dependency list. Dashboard extras are Streamlit. The demo runs without them.

## 2. Write the taxonomy before any model

Dark social is a closed set, not a vibe. `src/murmur/taxonomy.py` lists 16 channel groups and the family each one belongs to. Review sites are deliberately not dark social. A tracked software referral is not the same as a buyer saying a friend at Stripe texted them, so the software side keeps its own value, `referral`, and the buyer side uses `peer_referral`.

Proper nouns live in `ENTITIES`. An alias is the string a buyer might type. Short aliases are dangerous: "acquired" alone is not the Acquired podcast, "chief" alone is not a community. The matcher requires the alias as a whole token sequence.

Decision: one gazetteer, shared by the classifier and by anyone reading the code. The seed does not get a second secret list of sources.

## 3. Scrub contact details, then classify

Buyers paste emails and phone numbers into a one-line box. Those are not the attribution signal. "A VP at Notion" is the signal, so names and employers stay.

`src/murmur/pii.py` replaces emails, phone numbers with separators, SSN-shaped values, and long card numbers. The service stores the raw answer and the scrubbed answer. The classifier only sees the scrubbed text, which matters the day someone turns the LLM adapter on.

```bash
python - << 'PY'
from murmur.pii import scrub
print(scrub("ada@example.com heard Lenny's podcast"))
PY
```

## 4. Sign the link

A survey URL that is just the invitation id can be enumerated. `src/murmur/signing.py` puts `invitation_id` and an HMAC-SHA256 prefix into a URL-safe token. Submit and the HTML page both recompute the HMAC. A wrong secret or a flipped character is a 403, not an empty form that still accepts the post.

The webhook secret is a different credential. It guards intake, dispatch, and write-back. Survey respondents never see it. An empty webhook secret is rejected so a blank env var does not silently open the door.

## 5. Build the state machine

`SurveyService` is the product, and the HTTP layer is a shell around it. That split is why tests can advance a `FrozenClock` without sleeping, and why the seed can file 220 answers through the same method the API uses.

States are `scheduled`, `sent`, `reminded`, `responded`.

- Delay is `MURMUR_SURVEY_DELAY_SECONDS`. The demo uses 0 so the book builds immediately. A test sets 3600 and checks that an early dispatch sends nothing.
- The reminder delay is three days in the default config. Dispatch reminds an invitation only when status is still `sent`. After the reminder the status is `reminded`, so a second pass cannot nag again.
- `Idempotency-Key` on the event and on the answer stores the JSON body. A retry returns it with `replayed: true` and does not insert a second row.
- A different key after an answer is a 409. The first answer stands.

Deliveries are rows in `survey_deliveries`, not SMTP and not a Slack webhook. The body is the email copy or the Block Kit JSON. Turning on real delivery later does not require a new state machine.

Try the delay with the test rather than with a sleep:

```bash
pytest tests/test_survey_api.py::test_delay_one_reminder_and_slack -q
```

## 6. Classify with rules, and keep a door for a model

Free text in this domain is repetitive. The same shows, the same Slacks, and the same "friend from {company} DM'd me" show up every week. A rules model is inspectable, free, and stable enough to gate in CI.

`RulesClassifier.classify` folds case and apostrophes, finds gazetteer aliases, adds pattern hits, and keeps the best score. The priority is documented in `docs/dark-social-methodology.md` and in the module docstring. The important product choice is that a named dark-social entity beats an ad in the same sentence. The pixel already stored the ad.

Confidence is a monotone function of that score, capped at 0.97. It is there so the desk can show "how sure", not so anyone can treat 0.90 as a probability.

The LLM adapter exists because a team will ask for one. `MURMUR_LLM_PROVIDER=mock` returns the rules answer with method `llm_mock`, which lets the adapter's shape be tested on a plane. OpenAI, Anthropic, and Ollama are real HTTP calls, built but not used by `make demo`. Any failure falls back to rules. The eval refuses to score them, because a gate that depends on a network and a sampling temperature is not a gate.

```bash
python - << 'PY'
from murmur.classify.rules import RulesClassifier
c = RulesClassifier()
for text in [
    "heard your CEO on Lenny's podcast",
    "a VP in Pavilion Slack recommended you",
    "friend from Stripe DM'd me",
]:
    hit = c.classify(text)
    print(hit.channel_group, hit.specific_source, hit.confidence)
PY
```

## 7. Label sentences and refuse to move the goalposts

`evals/fixtures/buyer_responses.jsonl` is 102 lines. Each line has an id, the text, the channel, and the exact source. The set covers every channel, including negation and mixed cues.

`src/murmur/eval/metrics.py` implements accuracy and macro-F1 with no sklearn dependency, and `tests/test_metrics_and_eval.py` checks the F1 arithmetic on a four-row example so a broken metric cannot rubber-stamp the gate.

Macro-F1 is the average of per-class F1 over labels that appear in the gold set. Accuracy alone would let a rare class fall over. The thresholds in `evals/thresholds.json` are 0.95, 0.90, and 0.95 for accuracy, macro-F1, and exact source. The current rules model scores 1.000 on all three. The gate sits under that on purpose: one awkward new sentence should not flake CI, and a broken class should.

```bash
python -m murmur.eval
```

A miss prints the id, the text, the expected pair, the predicted pair, and the evidence string. Fix the rule or the label. Do not add the full sentence as an alias.

## 8. Generate a CRM that cannot be mistaken for a tenant

`src/murmur/crm/seed.py` builds 220 accounts. Company names are `{Prefix} {Suffix}`. Emails end in `@example.test`. The seller is Halcyon, a fictional forecast product.

Software last-touch is weighted toward the channels a real B2B CRM over-reports: direct, organic, paid, outbound. A conditional distribution then picks the latent buyer channel. Direct leads are usually a podcast, a community, or a peer. Paid leads usually stay paid. The latent channel selects a sentence from the fixture bank.

That last choice is a limitation and it is documented. The business totals are not a hidden test of the classifier. Generator QA (`channel_recovery` in `results.json`) checks the boring thing: the sentence that was submitted came back as the label it was given. Seed 11 recovers 125 of 125.

Win and loss is a quota, not a coin flip. With twenty paid opportunities, a 15% coin flip often lands on zero wins and the comparison looks broken. The generator marks `round(n * design_win_rate)` of the closed responder opportunities as won. The marts never see the design rate. They see `is_won` and `amount_arr`. If you change the quota, re-run `make demo` and replace the README table. Do not edit the README by hand.

Amounts use a channel base, a segment multiplier, and jitter, then round to the nearest hundred dollars. Peer and community bases are higher than paid search because that is the story the book is built to be able to measure. The measurement is still a sum, not a hardcoded headline.

```bash
python -m murmur.demo
```

The command deletes `data/murmur.sqlite`, `data/warehouse.duckdb`, and the two JSON reports, then rebuilds them. Stop Streamlit first if it has the warehouse open.

## 9. Model the ledger in SQL

Each file in `src/murmur/warehouse/sql` is one `CREATE OR REPLACE TABLE`. The numeric prefix is the dependency order. DuckDB attaches the SQLite file as `oltp` and runs the files. There is no dbt binary. The layer names are the dbt convention so a later move is a copy, not a rewrite.

Grain of the fact table `int_lead_attribution`: one lead. Software columns and self-report columns are both present. `hidden_dark_social` is 1 when the pixel says direct or organic and the buyer family is dark social.

Staging drops sandbox rows and does not select email, raw text, tokens, or simulator columns. `tests/test_reconciliation.py` builds a six-lead book with known dollars and asserts:

- dark-social won ARR is 80000
- the direct × podcast cell is one response and 30000 of won ARR
- software still calls the peer-referral win an outbound deal worth 50000
- the funnel is 5 / 6
- no model text contains `sim_latent`

That test is the contract. The 220-account test checks the seed-11 inequalities (dark social won ARR above paid, both non-zero, recovery 1.0, a single reminder) without freezing every dollar, except by re-running the same seed.

```bash
pytest tests/test_reconciliation.py -q
```

## 10. Write back two properties

`Self_Reported_Source__c` and `Dark_Social_Channel__c` are the names in the brief, and they are the names in the payload. The mock logs them. HubSpot's request is a PATCH to `/crm/v3/objects/contacts/{lead_id}`. Salesforce's is a PATCH to `/services/data/v59.0/sobjects/Lead/{lead_id}`.

The test does not hit the network. It passes an `opener` that records the URL and body. A missing token on a non-mock provider records `mock_fallback`. `make demo` logs 125 mock write-backs, one per response.

## 11. Serve three surfaces from one token

`src/murmur/api.py` and `src/murmur/pages.py`:

- `GET /s/{token}` and `POST /s/{token}` are the email page and the embed iframe. The form works without JavaScript.
- `GET /widget.js` reads `data-token` and inserts the iframe.
- `POST /v1/slack/payloads` returns the Block Kit JSON. `POST /v1/slack/interactions` accepts either a small JSON body or a Slack `payload=` form.
- `POST /v1/classify` is the lab's stateless call. A real LLM provider requires the webhook secret.
- `GET /v1/attribution/{mart}` reads a mart after `make demo`.
- `GET /preview` is the sandbox survey.

The home page is a short index, not a marketing site. Port 4317 is intentional. 3000 and 8080 are crowded.

```bash
make api
# in another shell, after make demo and a known lead:
curl -s http://127.0.0.1:4317/health
```

## 12. Build the desk last

Streamlit was last because the marts had to exist before the screens meant anything. `streamlit_app/app.py` reads DuckDB in read-only mode and closes the connection. Five views:

1. Survey lab. Classify a sentence, project it onto a seeded opportunity, optionally file it on the sandbox lead.
2. Mismatch matrix. Software channel by buyer family, won ARR, with Direct/Organic × dark social highlighted.
3. Economics. Self-reported win rate, ACV, won ARR, and the same deals grouped by software.
4. Sources. Podcasts, communities, and creators, with won ARR separate from influenced ARR.
5. Eval scorecard. The fixture report and the generator QA line, labelled as different things.

The lab's "file" button calls `reset_sandbox` so a presenter can submit more than once. Staging SQL drops `is_sandbox = 1`, which is why the seeded totals do not move.

```bash
make dashboard
```

Open http://127.0.0.1:4318.

## 13. Lock it in CI, Docker, and the demo command

`.github/workflows/ci.yml` installs the package, runs ruff, runs pytest, and runs `python -m murmur.eval`. The eval step is separate so the log shows the scorecard even though pytest already calls the same function.

`Dockerfile` installs the dashboard extra, runs as a non-root user, and starts `python -m murmur.serve`, which rebuilds the book and binds both ports. `docker-compose.yml` publishes 4317 and 4318. No API keys are baked in.

```bash
make ci
make demo
```

If you change a rule, a fixture, or the seed, the dollar table in the README is now wrong until you paste the new demo output. That is the point of "measured numbers only."

## 14. What was left out on purpose

- No auth on the desk. It is a local operator tool.
- No Redis. The rate limiter documents the contract and lives in memory.
- No real email transport. The delivery row is the send.
- No dbt CLI. The SQL is still layered like dbt.
- No claim that 37% is a win rate you can take to a budget meeting. It is 17 wins out of 46 closed responder opportunities in a synthetic book whose win flags were quota'd to a design rate.

Read `docs/dark-social-methodology.md` before you put a number from this repo on a slide.

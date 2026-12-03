# Data dictionary

All timestamps are UTC `YYYY-MM-DDTHH:MM:SSZ`. Amounts are annual contract value in dollars. `is_sandbox = 1` marks the survey-lab lead and is excluded from every mart.

Simulator columns `sim_latent_channel` and `sim_latent_source` exist on `crm_leads` so generator QA can compare intent to the stored classification. No SQL model selects them.

## crm_accounts

| Column | Meaning |
| --- | --- |
| account_id | Primary key. `acct_####` in the book |
| name | Fictional company name |
| segment | `smb`, `mid_market`, or `enterprise` |
| industry | One of ten fictional-book industries |
| employee_count | Drawn inside the segment's range |
| is_sandbox | 1 for the lab account |

## crm_contacts

| Column | Meaning |
| --- | --- |
| contact_id | Primary key |
| account_id | Parent account |
| full_name | Generated name |
| email | Always `@example.test` in the book |
| title | Buyer title used only as CRM color |
| is_sandbox | 1 for the lab contact |

## crm_leads

| Column | Meaning |
| --- | --- |
| lead_id | Primary key. Join key for invitations and opportunities |
| trigger_event | `signup` or `demo_booked` |
| created_at | When the lead entered the book |
| utm_source, utm_medium, utm_campaign | Software-tracked fields. Never updated by a survey |
| last_touch_channel | `direct`, `organic_search`, `paid_search`, `paid_social`, `outbound`, `partner`, or `referral` |
| last_touch_detail | Short label for the software source, such as `google / cpc` |
| sim_latent_channel | Generator intent. Not a mart input |
| sim_latent_source | Generator intent source. Not a mart input |
| is_sandbox | 1 for the lab lead |

## crm_opportunities

| Column | Meaning |
| --- | --- |
| opportunity_id | Primary key |
| lead_id | One opportunity per lead in this book |
| stage | `discovery`, `evaluation`, `negotiation`, `closed_won`, `closed_lost` |
| amount_arr | Annual contract value |
| is_won | 1 if closed won |
| is_closed | 1 if closed won or closed lost |
| closed_at | Null while open |

Win rate = `is_won / is_closed` among rows in the cohort. ACV = average `amount_arr` where `is_won = 1`. Open pipeline = sum of `amount_arr` where `is_closed = 0`.

## survey_invitations

| Column | Meaning |
| --- | --- |
| invitation_id | Primary key |
| lead_id | The CRM lead |
| medium | `web`, `email`, or `slack`. Chosen at ingest |
| token | HMAC capability. Required to read or submit |
| status | `scheduled`, `sent`, `reminded`, `responded` |
| scheduled_at | When dispatch is allowed to send |
| sent_at | When the initial delivery was recorded |
| reminded_at | When the single reminder was recorded. Null if none |
| responded_at | When the answer landed |
| idempotency_key | Webhook key, if the caller sent one |
| is_sandbox | Copied from the lead |

## survey_responses

| Column | Meaning |
| --- | --- |
| response_id | Primary key |
| invitation_id | Parent invitation. One answer in normal use |
| submitted_via | `web_embed`, `email_link`, or `slack` |
| raw_text | The buyer's text, including anything later scrubbed |
| scrubbed_text | Email, phone, SSN-shaped, and card numbers replaced |
| idempotency_key | Submit key, if the caller sent one |

Raw text is operational audit. Staging models select `scrubbed_text` only.

## classifications

| Column | Meaning |
| --- | --- |
| classification_id | Primary key |
| response_id | Parent answer |
| channel_group | One of the 16 taxonomy values |
| specific_source | Canonical name: a show, a community, `peer at Stripe`, `Google Ads` |
| confidence | 0 to 0.97 from the winning rule score, or the model if an LLM answered |
| verbatim_quote | Scrubbed answer |
| method | `rules`, `llm_mock`, `openai`, `anthropic`, `ollama`, or `rules_fallback` |
| evidence | The alias or pattern that won, for the lab |

## survey_deliveries

One row per actual send. `kind` is `initial` or `reminder`. `body` is the email text or the Slack JSON. The demo does not transmit it.

## idempotency_keys

Primary key `(scope, idempotency_key)`. `scope` is `event` or `response`. `body_json` is the response that will be replayed.

## crm_writebacks

| Column | Meaning |
| --- | --- |
| lead_id | CRM lead |
| provider | `mock`, `hubspot`, or `salesforce` |
| self_reported_source | Value written to `Self_Reported_Source__c` |
| dark_social_channel | Value written to `Dark_Social_Channel__c` |
| status | `mock`, `mock_fallback`, or `pushed` |
| payload_json | The body that was or would be sent |

Re-writing a lead replaces the previous log row.

## Marts

| Table | Grain | Notes |
| --- | --- | --- |
| `stg_crm_accounts` | account | Sandbox dropped. No email |
| `stg_crm_leads` | lead | No simulator columns, no email |
| `stg_crm_opportunities` | opportunity | |
| `stg_survey_invitations` | invitation | Token not staged |
| `stg_survey_responses` | response | Scrubbed text only |
| `stg_classifications` | classification | |
| `int_response_classified` | latest response per invitation | Adds `self_reported_family` |
| `int_lead_attribution` | lead | Software and self-report side by side. `hidden_dark_social` flag |
| `mart_survey_funnel` | one row | `response_rate = responded / sent` |
| `mart_mismatch_matrix` | software channel × self-reported channel | Responders only. Counts, won ARR, open pipeline |
| `mart_channel_economics` | self-reported family | Responder opportunities |
| `mart_software_economics` | software family | Same responder opportunities |
| `mart_source_leaderboard` | dark-social channel × source | `influenced_arr = won ARR + open pipeline` |
| `mart_hybrid_opportunities` | opportunity | The lab's deal picker |
| `mart_hidden_dark_social` | one row | Software Direct or Organic, buyer dark social |

### Family map

| Family | Channels |
| --- | --- |
| dark_social | podcast, private_community, peer_referral, linkedin_organic, event_offline, newsletter, youtube, analyst, dark_social_other |
| paid | paid_search, paid_social |
| outbound | outbound |
| partner | partner |
| other | organic_search, direct, review_site |

Software `referral` (a tracked referral code) is family `tracked_referral`. It is not the same thing as a buyer saying a friend at Stripe texted them.

Review sites stay in `other`. Buyers report them, and they are usually pixel-visible, so they are not counted as dark social.

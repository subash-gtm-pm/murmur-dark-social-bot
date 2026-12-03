-- mart_hybrid_opportunities
-- Grain: one opportunity that was surveyed. Both attributions are kept.
CREATE OR REPLACE TABLE mart_hybrid_opportunities AS
SELECT
  opportunity_id,
  opportunity_name,
  account_name,
  segment,
  industry,
  lead_id,
  stage,
  amount_arr,
  is_won,
  is_closed,
  software_channel,
  software_detail,
  utm_source,
  utm_medium,
  utm_campaign,
  self_reported_channel,
  specific_source,
  self_reported_family,
  software_family,
  confidence,
  verbatim_quote,
  survey_medium,
  trigger_event,
  hidden_dark_social
FROM int_lead_attribution
WHERE opportunity_id IS NOT NULL;

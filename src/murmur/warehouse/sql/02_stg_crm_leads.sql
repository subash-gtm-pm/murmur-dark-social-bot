-- stg_crm_leads
-- Grain: one row per non-sandbox lead. Email and simulator columns stay in OLTP.
CREATE OR REPLACE TABLE stg_crm_leads AS
SELECT
  lead_id,
  account_id,
  contact_id,
  trigger_event,
  created_at,
  utm_source,
  utm_medium,
  utm_campaign,
  last_touch_channel,
  last_touch_detail
FROM oltp.crm_leads
WHERE is_sandbox = 0;

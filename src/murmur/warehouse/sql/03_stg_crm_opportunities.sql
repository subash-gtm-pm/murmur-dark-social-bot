-- stg_crm_opportunities
-- Grain: one row per non-sandbox opportunity. amount_arr is annual contract value.
CREATE OR REPLACE TABLE stg_crm_opportunities AS
SELECT
  opportunity_id,
  account_id,
  lead_id,
  name AS opportunity_name,
  stage,
  CAST(amount_arr AS DOUBLE) AS amount_arr,
  created_at,
  closed_at,
  CAST(is_won AS INTEGER) AS is_won,
  CAST(is_closed AS INTEGER) AS is_closed
FROM oltp.crm_opportunities
WHERE is_sandbox = 0;

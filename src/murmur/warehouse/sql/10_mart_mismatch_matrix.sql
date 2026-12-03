-- mart_mismatch_matrix
-- Grain: software last-touch channel by self-reported channel, responders only.
CREATE OR REPLACE TABLE mart_mismatch_matrix AS
SELECT
  software_channel,
  self_reported_channel,
  self_reported_family,
  COUNT(*) AS responses,
  COUNT(opportunity_id) AS opportunities,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_won = 1), 0) AS won_arr,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_closed = 0), 0) AS open_pipeline
FROM int_lead_attribution
WHERE self_reported_channel IS NOT NULL
GROUP BY 1, 2, 3
ORDER BY 1, 2;

-- mart_hidden_dark_social
-- Deals whose software last touch is Direct or Organic and whose buyer named a dark-social source.
CREATE OR REPLACE TABLE mart_hidden_dark_social AS
SELECT
  COUNT(opportunity_id) AS opportunities,
  COUNT(*) FILTER (WHERE is_won = 1) AS won,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_won = 1), 0) AS won_arr,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_closed = 0), 0) AS open_pipeline
FROM int_lead_attribution
WHERE hidden_dark_social = 1
  AND opportunity_id IS NOT NULL;

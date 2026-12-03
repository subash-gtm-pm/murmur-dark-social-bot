-- mart_channel_economics
-- Grain: self-reported family, responder opportunities only.
-- win_rate = won / closed. acv = average closed-won ARR. Open pipeline is not revenue.
CREATE OR REPLACE TABLE mart_channel_economics AS
SELECT
  self_reported_family AS family,
  COUNT(opportunity_id) AS opportunities,
  COUNT(*) FILTER (WHERE is_won = 1) AS won,
  COUNT(*) FILTER (WHERE is_closed = 1 AND is_won = 0) AS lost,
  COUNT(*) FILTER (WHERE is_closed = 1) AS closed,
  COUNT(*) FILTER (WHERE is_won = 1) * 1.0
    / NULLIF(COUNT(*) FILTER (WHERE is_closed = 1), 0) AS win_rate,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_won = 1), 0) AS won_arr,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_closed = 0), 0) AS open_pipeline,
  AVG(amount_arr) FILTER (WHERE is_won = 1) AS acv
FROM int_lead_attribution
WHERE opportunity_id IS NOT NULL
  AND self_reported_family IS NOT NULL
GROUP BY 1
ORDER BY won_arr DESC;

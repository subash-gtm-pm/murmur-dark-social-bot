-- mart_source_leaderboard
-- Grain: dark-social channel and specific source.
-- influenced_arr = closed-won ARR + open pipeline. Open pipeline is not revenue.
CREATE OR REPLACE TABLE mart_source_leaderboard AS
SELECT
  self_reported_channel AS channel_group,
  specific_source,
  COUNT(opportunity_id) AS opportunities,
  COUNT(*) FILTER (WHERE is_won = 1) AS won,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_won = 1), 0) AS won_arr,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_closed = 0), 0) AS open_pipeline,
  COALESCE(SUM(amount_arr) FILTER (WHERE is_won = 1), 0)
    + COALESCE(SUM(amount_arr) FILTER (WHERE is_closed = 0), 0) AS influenced_arr
FROM int_lead_attribution
WHERE self_reported_family = 'dark_social'
  AND opportunity_id IS NOT NULL
GROUP BY 1, 2
ORDER BY influenced_arr DESC;

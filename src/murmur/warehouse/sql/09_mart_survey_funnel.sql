-- mart_survey_funnel
-- Grain: one row for the book. response_rate = responded / sent.
CREATE OR REPLACE TABLE mart_survey_funnel AS
SELECT
  COUNT(*) AS invitations,
  COUNT(*) FILTER (WHERE invitation_status <> 'scheduled') AS sent,
  COUNT(*) FILTER (WHERE reminded_at IS NOT NULL) AS reminded,
  COUNT(*) FILTER (WHERE invitation_status = 'responded') AS responded,
  COUNT(*) FILTER (WHERE invitation_status = 'responded') * 1.0
    / NULLIF(COUNT(*) FILTER (WHERE invitation_status <> 'scheduled'), 0) AS response_rate,
  COUNT(*) FILTER (WHERE trigger_event = 'signup') AS signup_invitations,
  COUNT(*) FILTER (WHERE trigger_event = 'demo_booked') AS demo_invitations
FROM int_lead_attribution;

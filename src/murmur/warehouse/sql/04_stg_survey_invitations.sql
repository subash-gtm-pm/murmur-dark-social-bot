-- stg_survey_invitations
-- Grain: one invitation per lead. Tokens are not staged.
CREATE OR REPLACE TABLE stg_survey_invitations AS
SELECT
  invitation_id,
  lead_id,
  account_id,
  contact_id,
  trigger_event,
  medium,
  status,
  scheduled_at,
  sent_at,
  reminded_at,
  responded_at
FROM oltp.survey_invitations
WHERE is_sandbox = 0;

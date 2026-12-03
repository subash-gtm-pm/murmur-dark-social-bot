-- stg_survey_responses
-- Grain: one submitted answer. Raw text is not staged; scrubbed text is.
CREATE OR REPLACE TABLE stg_survey_responses AS
SELECT
  r.response_id,
  r.invitation_id,
  r.submitted_via,
  r.scrubbed_text,
  r.created_at
FROM oltp.survey_responses AS r
JOIN oltp.survey_invitations AS i ON i.invitation_id = r.invitation_id
WHERE i.is_sandbox = 0;

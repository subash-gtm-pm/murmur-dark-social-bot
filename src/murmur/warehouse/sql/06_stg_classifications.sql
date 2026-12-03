-- stg_classifications
-- Grain: one rules or LLM classification of a non-sandbox response.
CREATE OR REPLACE TABLE stg_classifications AS
SELECT
  c.classification_id,
  c.response_id,
  c.channel_group,
  c.specific_source,
  c.confidence,
  c.verbatim_quote,
  c.method,
  c.evidence,
  c.created_at
FROM oltp.classifications AS c
JOIN oltp.survey_responses AS r ON r.response_id = c.response_id
JOIN oltp.survey_invitations AS i ON i.invitation_id = r.invitation_id
WHERE i.is_sandbox = 0;

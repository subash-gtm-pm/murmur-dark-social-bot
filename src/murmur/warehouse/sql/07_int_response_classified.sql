-- int_response_classified
-- Grain: latest response per invitation, with the dark-social family label.
CREATE OR REPLACE TABLE int_response_classified AS
SELECT
  r.response_id,
  r.invitation_id,
  r.submitted_via,
  r.created_at AS responded_at,
  c.channel_group AS self_reported_channel,
  c.specific_source,
  c.confidence,
  c.verbatim_quote,
  c.method AS classification_method,
  c.evidence,
  CASE
    WHEN c.channel_group IN (
      'podcast', 'private_community', 'peer_referral', 'linkedin_organic',
      'event_offline', 'newsletter', 'youtube', 'analyst', 'dark_social_other'
    ) THEN 'dark_social'
    WHEN c.channel_group IN ('paid_search', 'paid_social') THEN 'paid'
    WHEN c.channel_group = 'outbound' THEN 'outbound'
    WHEN c.channel_group = 'partner' THEN 'partner'
    ELSE 'other'
  END AS self_reported_family
FROM stg_survey_responses AS r
JOIN stg_classifications AS c ON c.response_id = r.response_id
QUALIFY row_number() OVER (PARTITION BY r.invitation_id ORDER BY r.created_at DESC) = 1;

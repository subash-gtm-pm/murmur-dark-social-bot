-- int_lead_attribution
-- Grain: one lead. Software last touch is preserved beside the buyer answer.
-- hidden_dark_social marks deals the pixel called Direct or Organic and the
-- buyer credited to a dark-social channel. Simulator truth is not an input.
CREATE OR REPLACE TABLE int_lead_attribution AS
SELECT
  i.invitation_id,
  i.lead_id,
  i.account_id,
  i.trigger_event,
  i.medium AS survey_medium,
  i.status AS invitation_status,
  i.sent_at,
  i.reminded_at,
  rc.response_id,
  rc.submitted_via,
  rc.responded_at,
  rc.self_reported_channel,
  rc.specific_source,
  rc.confidence,
  rc.verbatim_quote,
  rc.classification_method,
  rc.self_reported_family,
  l.last_touch_channel AS software_channel,
  l.last_touch_detail AS software_detail,
  l.utm_source,
  l.utm_medium,
  l.utm_campaign,
  CASE
    WHEN l.last_touch_channel IN ('paid_search', 'paid_social') THEN 'paid'
    WHEN l.last_touch_channel = 'outbound' THEN 'outbound'
    WHEN l.last_touch_channel = 'partner' THEN 'partner'
    WHEN l.last_touch_channel = 'referral' THEN 'tracked_referral'
    WHEN l.last_touch_channel IN ('direct', 'organic_search') THEN 'direct_organic'
    ELSE 'other'
  END AS software_family,
  a.account_name,
  a.segment,
  a.industry,
  o.opportunity_id,
  o.opportunity_name,
  o.stage,
  o.amount_arr,
  o.is_won,
  o.is_closed,
  CASE
    WHEN rc.self_reported_family = 'dark_social'
      AND l.last_touch_channel IN ('direct', 'organic_search') THEN 1
    ELSE 0
  END AS hidden_dark_social
FROM stg_survey_invitations AS i
JOIN stg_crm_leads AS l ON l.lead_id = i.lead_id
JOIN stg_crm_accounts AS a ON a.account_id = i.account_id
LEFT JOIN int_response_classified AS rc ON rc.invitation_id = i.invitation_id
LEFT JOIN stg_crm_opportunities AS o ON o.lead_id = i.lead_id
-- One row per lead. If a lead ever has two opportunities, keep the larger
-- amount so won ARR is not summed twice. The seeded book inserts one each.
QUALIFY row_number() OVER (
  PARTITION BY i.lead_id
  ORDER BY COALESCE(o.amount_arr, 0) DESC, i.invitation_id
) = 1;

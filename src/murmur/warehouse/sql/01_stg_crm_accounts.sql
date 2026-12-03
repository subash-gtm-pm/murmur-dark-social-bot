-- stg_crm_accounts
-- Grain: one row per non-sandbox account. Simulator columns are not staged.
CREATE OR REPLACE TABLE stg_crm_accounts AS
SELECT
  account_id,
  name AS account_name,
  segment,
  industry,
  employee_count
FROM oltp.crm_accounts
WHERE is_sandbox = 0;

"""Shared test constructors. Imported by tests, not by conftest-as-a-module."""

from __future__ import annotations

from pathlib import Path

from murmur.config import Settings


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    values: dict[str, object] = {
        "data_dir": data,
        "signing_secret": "test-secret",
        "webhook_secret": "test-hook",
        "survey_delay_seconds": 0,
        "reminder_delay_seconds": 3600,
        "classifier": "rules",
        "llm_provider": "mock",
        "crm_provider": "mock",
        "rate_limit_per_minute": 1000,
        "public_base_url": "http://test",
        "demo_seed": 11,
        "public_classify": True,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def hook(secret: str = "test-hook") -> dict[str, str]:
    return {"X-Murmur-Webhook-Secret": secret}


def insert_lead(store, lead_id: str = "lead_test", **extra: object) -> None:
    account_id = str(extra.get("account_id", "acct_test"))
    if (
        store.fetchone("SELECT account_id FROM crm_accounts WHERE account_id = ?", (account_id,))
        is None
    ):
        store.execute(
            """
            INSERT INTO crm_accounts (account_id, name, segment, industry, employee_count, is_sandbox)
            VALUES (?, 'Test Co', 'smb', 'Software', 50, ?)
            """,
            (account_id, int(extra.get("is_sandbox", 0))),
        )
        store.execute(
            """
            INSERT INTO crm_contacts (contact_id, account_id, full_name, email, title, is_sandbox)
            VALUES (?, ?, 'Test Buyer', 'buyer@example.test', 'RevOps', ?)
            """,
            (str(extra.get("contact_id", "ctc_test")), account_id, int(extra.get("is_sandbox", 0))),
        )
    store.execute(
        """
        INSERT INTO crm_leads (
          lead_id, account_id, contact_id, trigger_event, created_at,
          utm_source, utm_medium, utm_campaign, last_touch_channel, last_touch_detail,
          is_sandbox
        ) VALUES (?, ?, ?, 'demo_booked', '2026-06-01T12:00:00Z',
                  '(direct)', '(none)', '(direct)', ?, '(direct)', ?)
        """,
        (
            lead_id,
            account_id,
            str(extra.get("contact_id", "ctc_test")),
            str(extra.get("last_touch_channel", "direct")),
            int(extra.get("is_sandbox", 0)),
        ),
    )

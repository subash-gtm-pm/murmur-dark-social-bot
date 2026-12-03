"""SQLite operational store: CRM extract, survey state, idempotency, write-back log."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS crm_accounts (
  account_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  segment TEXT NOT NULL,
  industry TEXT NOT NULL,
  employee_count INTEGER NOT NULL,
  is_sandbox INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS crm_contacts (
  contact_id TEXT PRIMARY KEY,
  account_id TEXT NOT NULL,
  full_name TEXT NOT NULL,
  email TEXT NOT NULL,
  title TEXT NOT NULL,
  is_sandbox INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS crm_leads (
  lead_id TEXT PRIMARY KEY,
  account_id TEXT NOT NULL,
  contact_id TEXT NOT NULL,
  trigger_event TEXT NOT NULL,
  created_at TEXT NOT NULL,
  utm_source TEXT NOT NULL,
  utm_medium TEXT NOT NULL,
  utm_campaign TEXT NOT NULL,
  last_touch_channel TEXT NOT NULL,
  last_touch_detail TEXT NOT NULL,
  sim_latent_channel TEXT,
  sim_latent_source TEXT,
  is_sandbox INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS crm_opportunities (
  opportunity_id TEXT PRIMARY KEY,
  account_id TEXT NOT NULL,
  lead_id TEXT NOT NULL,
  name TEXT NOT NULL,
  stage TEXT NOT NULL,
  amount_arr REAL NOT NULL,
  created_at TEXT NOT NULL,
  closed_at TEXT,
  is_won INTEGER NOT NULL,
  is_closed INTEGER NOT NULL,
  is_sandbox INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS survey_invitations (
  invitation_id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL,
  account_id TEXT NOT NULL,
  contact_id TEXT NOT NULL,
  trigger_event TEXT NOT NULL,
  medium TEXT NOT NULL,
  token TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL,
  scheduled_at TEXT NOT NULL,
  sent_at TEXT,
  reminded_at TEXT,
  responded_at TEXT,
  idempotency_key TEXT,
  is_sandbox INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS survey_responses (
  response_id TEXT PRIMARY KEY,
  invitation_id TEXT NOT NULL,
  submitted_via TEXT NOT NULL,
  raw_text TEXT NOT NULL,
  scrubbed_text TEXT NOT NULL,
  created_at TEXT NOT NULL,
  idempotency_key TEXT
);

CREATE TABLE IF NOT EXISTS classifications (
  classification_id TEXT PRIMARY KEY,
  response_id TEXT NOT NULL,
  channel_group TEXT NOT NULL,
  specific_source TEXT NOT NULL,
  confidence REAL NOT NULL,
  verbatim_quote TEXT NOT NULL,
  method TEXT NOT NULL,
  evidence TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS survey_deliveries (
  delivery_id TEXT PRIMARY KEY,
  invitation_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  medium TEXT NOT NULL,
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS idempotency_keys (
  scope TEXT NOT NULL,
  idempotency_key TEXT NOT NULL,
  body_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (scope, idempotency_key)
);

CREATE TABLE IF NOT EXISTS crm_writebacks (
  writeback_id TEXT PRIMARY KEY,
  lead_id TEXT NOT NULL,
  provider TEXT NOT NULL,
  self_reported_source TEXT NOT NULL,
  dark_social_channel TEXT NOT NULL,
  status TEXT NOT NULL,
  payload_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_inv_lead ON survey_invitations(lead_id);
CREATE INDEX IF NOT EXISTS idx_inv_status ON survey_invitations(status);
CREATE INDEX IF NOT EXISTS idx_resp_inv ON survey_responses(invitation_id);
CREATE INDEX IF NOT EXISTS idx_cls_resp ON classifications(response_id);
CREATE INDEX IF NOT EXISTS idx_opp_lead ON crm_opportunities(lead_id);
"""


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            con.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.connect() as con:
            return [dict(row) for row in con.execute(sql, params).fetchall()]

    def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.connect() as con:
            row = con.execute(sql, params).fetchone()
            return dict(row) if row else None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        with self.connect() as con:
            con.execute(sql, params)

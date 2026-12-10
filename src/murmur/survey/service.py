"""Post-signup and post-demo survey flow.

States: scheduled -> sent -> reminded -> responded.
A lead gets one invitation. Replay of an idempotency key returns the original
body. A second answer without that key is a 409. The reminder fires once.
"""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from typing import Any

from murmur.classify.llm import LLMClassifier
from murmur.classify.rules import Classification, RulesClassifier
from murmur.clock import Clock, from_iso, to_iso
from murmur.config import Settings
from murmur.db import Store
from murmur.errors import AlreadyResponded, InvalidAnswer, InvalidToken, UnknownLead
from murmur.pii import scrub
from murmur.signing import read_invitation_id, sign_invitation

SANDBOX_LEAD = "lead_sandbox"
SANDBOX_ACCOUNT = "acct_sandbox"
SANDBOX_CONTACT = "ctc_sandbox"


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def slack_payload(token: str) -> dict[str, Any]:
    return {
        "text": "How did you hear about us?",
        "private_metadata": token,
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "How did you hear about us? One line is enough.",
                },
            },
            {
                "type": "input",
                "block_id": "attribution",
                "label": {"type": "plain_text", "text": "Source"},
                "element": {
                    "type": "plain_text_input",
                    "action_id": "answer",
                    "multiline": True,
                    "placeholder": {
                        "type": "plain_text",
                        "text": "A podcast, a Slack, a person",
                    },
                },
            },
        ],
    }


def parse_slack_submission(payload: dict[str, Any]) -> tuple[str, str]:
    """Accept a simplified JSON body or a Slack view/block payload."""
    if payload.get("token") and payload.get("answer"):
        return str(payload["token"]), str(payload["answer"])
    token = str(payload.get("private_metadata") or "")
    view = payload.get("view") or {}
    if not token:
        token = str(view.get("private_metadata") or "")
    values = (view.get("state") or {}).get("values") or payload.get("state", {}).get("values", {})
    answer = ""
    block = values.get("attribution") or {}
    element = block.get("answer") or {}
    if isinstance(element, dict):
        answer = str(element.get("value") or "")
    if not token or not answer:
        raise InvalidAnswer()
    return token, answer


class SurveyService:
    def __init__(
        self,
        store: Store,
        settings: Settings,
        classifier: RulesClassifier | LLMClassifier,
        clock: Clock,
    ) -> None:
        self.store = store
        self.settings = settings
        self.classifier = classifier
        self.clock = clock

    def survey_url(self, token: str) -> str:
        return f"{self.settings.public_base_url.rstrip('/')}/s/{token}"

    def ingest_event(
        self,
        *,
        lead_id: str,
        event_type: str,
        medium: str | None,
        idempotency_key: str | None,
    ) -> dict[str, Any]:
        """Create one invitation per lead. A retried webhook returns the first body.

        A second event with a new key still returns the existing invitation
        (`deduped`) so a signup and a demo booking do not send two surveys.
        """
        if idempotency_key:
            prior = self.store.fetchone(
                "SELECT body_json FROM idempotency_keys WHERE scope = ? AND idempotency_key = ?",
                ("event", idempotency_key),
            )
            if prior:
                body = json.loads(prior["body_json"])
                body["replayed"] = True
                return body

        lead = self.store.fetchone("SELECT * FROM crm_leads WHERE lead_id = ?", (lead_id,))
        if lead is None:
            raise UnknownLead()
        existing = self.store.fetchone(
            "SELECT * FROM survey_invitations WHERE lead_id = ? ORDER BY scheduled_at LIMIT 1",
            (lead_id,),
        )
        if existing:
            body = self._invitation_body(existing, created=False, deduped=True)
            self._remember("event", idempotency_key, body)
            return body

        now = self.clock.now()
        invitation_id = new_id("inv")
        token = sign_invitation(invitation_id, self.settings.signing_secret)
        scheduled = now + timedelta(seconds=self.settings.survey_delay_seconds)
        chosen_medium = medium or "web"
        self.store.execute(
            """
            INSERT INTO survey_invitations (
              invitation_id, lead_id, account_id, contact_id, trigger_event, medium,
              token, status, scheduled_at, idempotency_key, is_sandbox
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'scheduled', ?, ?, ?)
            """,
            (
                invitation_id,
                lead_id,
                lead["account_id"],
                lead["contact_id"],
                event_type,
                chosen_medium,
                token,
                to_iso(scheduled),
                idempotency_key,
                lead["is_sandbox"],
            ),
        )
        stored = self._require_invitation(invitation_id)
        body = self._invitation_body(stored, created=True, deduped=False)
        self._remember("event", idempotency_key, body)
        return body

    def dispatch_due(self) -> dict[str, Any]:
        """Send due surveys, then remind once.

        The reminder query requires status `sent`. After the nudge the status
        becomes `reminded`, so a second dispatch cannot nag the same buyer.
        """
        now = self.clock.now()
        now_iso = to_iso(now)
        sent_ids: list[str] = []
        reminded_ids: list[str] = []
        due = self.store.fetchall(
            """
            SELECT * FROM survey_invitations
            WHERE status = 'scheduled' AND scheduled_at <= ?
            ORDER BY scheduled_at
            """,
            (now_iso,),
        )
        for invitation in due:
            self._mark_sent(invitation, now_iso)
            sent_ids.append(invitation["invitation_id"])
        cutoff = to_iso(now - timedelta(seconds=self.settings.reminder_delay_seconds))
        remind = self.store.fetchall(
            """
            SELECT * FROM survey_invitations
            WHERE status = 'sent' AND reminded_at IS NULL AND sent_at <= ?
            ORDER BY sent_at
            """,
            (cutoff,),
        )
        for invitation in remind:
            self._mark_reminded(invitation, now_iso)
            reminded_ids.append(invitation["invitation_id"])
        return {"sent": sent_ids, "reminded": reminded_ids}

    def submit_response(
        self,
        token: str,
        answer: str,
        submitted_via: str,
        idempotency_key: str | None,
    ) -> dict[str, Any]:
        if idempotency_key:
            prior = self.store.fetchone(
                "SELECT body_json FROM idempotency_keys WHERE scope = ? AND idempotency_key = ?",
                ("response", idempotency_key),
            )
            if prior:
                body = json.loads(prior["body_json"])
                body["replayed"] = True
                return body

        invitation = self.invitation_from_token(token)
        if invitation["status"] == "responded":
            raise AlreadyResponded()
        scrubbed = scrub(answer or "")
        if len(scrubbed) < 2:
            raise InvalidAnswer()
        classification = self.classifier.classify(scrubbed)
        if not isinstance(classification, Classification):
            raise TypeError("classifier must return Classification")
        response_id = new_id("rsp")
        classification_id = new_id("cls")
        now_iso = to_iso(self.clock.now())
        with self.store.connect() as con:
            current = con.execute(
                "SELECT status FROM survey_invitations WHERE invitation_id = ?",
                (invitation["invitation_id"],),
            ).fetchone()
            if current is None or current["status"] == "responded":
                raise AlreadyResponded()
            con.execute(
                """
                INSERT INTO survey_responses (
                  response_id, invitation_id, submitted_via, raw_text, scrubbed_text,
                  created_at, idempotency_key
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    response_id,
                    invitation["invitation_id"],
                    submitted_via,
                    answer,
                    scrubbed,
                    now_iso,
                    idempotency_key,
                ),
            )
            con.execute(
                """
                INSERT INTO classifications (
                  classification_id, response_id, channel_group, specific_source,
                  confidence, verbatim_quote, method, evidence, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    classification_id,
                    response_id,
                    classification.channel_group,
                    classification.specific_source,
                    classification.confidence,
                    classification.verbatim_quote,
                    classification.method,
                    classification.evidence,
                    now_iso,
                ),
            )
            con.execute(
                """
                UPDATE survey_invitations
                SET status = 'responded', responded_at = ?
                WHERE invitation_id = ?
                """,
                (now_iso, invitation["invitation_id"]),
            )
        body = {
            "response_id": response_id,
            "invitation_id": invitation["invitation_id"],
            "lead_id": invitation["lead_id"],
            "submitted_via": submitted_via,
            "channel_group": classification.channel_group,
            "specific_source": classification.specific_source,
            "confidence": classification.confidence,
            "verbatim_quote": classification.verbatim_quote,
            "method": classification.method,
            "evidence": classification.evidence,
            "replayed": False,
        }
        self._remember("response", idempotency_key, body)
        return body

    def invitation_from_token(self, token: str) -> dict[str, Any]:
        try:
            invitation_id = read_invitation_id(token, self.settings.signing_secret)
        except InvalidToken:
            raise
        row = self.store.fetchone(
            "SELECT * FROM survey_invitations WHERE invitation_id = ?",
            (invitation_id,),
        )
        if row is None or row["token"] != token:
            raise InvalidToken()
        return row

    def funnel(self) -> dict[str, Any]:
        row = self.store.fetchone(
            """
            SELECT
              COUNT(*) AS invitations,
              SUM(CASE WHEN status != 'scheduled' THEN 1 ELSE 0 END) AS sent,
              SUM(CASE WHEN reminded_at IS NOT NULL THEN 1 ELSE 0 END) AS reminded,
              SUM(CASE WHEN status = 'responded' THEN 1 ELSE 0 END) AS responded
            FROM survey_invitations
            WHERE is_sandbox = 0
            """
        )
        assert row is not None
        sent = int(row["sent"] or 0)
        responded = int(row["responded"] or 0)
        return {
            "invitations": int(row["invitations"] or 0),
            "sent": sent,
            "reminded": int(row["reminded"] or 0),
            "responded": responded,
            "response_rate": (responded / sent) if sent else 0.0,
        }

    def ensure_sandbox(self) -> dict[str, Any]:
        if (
            self.store.fetchone("SELECT lead_id FROM crm_leads WHERE lead_id = ?", (SANDBOX_LEAD,))
            is None
        ):
            self.store.execute(
                """
                INSERT INTO crm_accounts (
                  account_id, name, segment, industry, employee_count, is_sandbox
                ) VALUES (?, 'Sandbox Buyer', 'smb', 'Software', 40, 1)
                """,
                (SANDBOX_ACCOUNT,),
            )
            self.store.execute(
                """
                INSERT INTO crm_contacts (
                  contact_id, account_id, full_name, email, title, is_sandbox
                ) VALUES (?, ?, 'Sandbox Buyer', 'sandbox@example.test', 'RevOps', 1)
                """,
                (SANDBOX_CONTACT, SANDBOX_ACCOUNT),
            )
            now_iso = to_iso(self.clock.now())
            self.store.execute(
                """
                INSERT INTO crm_leads (
                  lead_id, account_id, contact_id, trigger_event, created_at,
                  utm_source, utm_medium, utm_campaign, last_touch_channel,
                  last_touch_detail, is_sandbox
                ) VALUES (?, ?, ?, 'demo_booked', ?, '(direct)', '(none)', '(direct)',
                          'direct', '(direct)', 1)
                """,
                (SANDBOX_LEAD, SANDBOX_ACCOUNT, SANDBOX_CONTACT, now_iso),
            )
        existing = self.store.fetchone(
            "SELECT * FROM survey_invitations WHERE lead_id = ?",
            (SANDBOX_LEAD,),
        )
        if existing:
            return self._invitation_body(existing, created=False, deduped=True)
        return self.ingest_event(
            lead_id=SANDBOX_LEAD,
            event_type="demo_booked",
            medium="web",
            idempotency_key=None,
        )

    def reset_sandbox(self) -> dict[str, Any]:
        with self.store.connect() as con:
            invitations = [
                row["invitation_id"]
                for row in con.execute(
                    "SELECT invitation_id FROM survey_invitations WHERE lead_id = ?",
                    (SANDBOX_LEAD,),
                ).fetchall()
            ]
            for invitation_id in invitations:
                con.execute(
                    """
                    DELETE FROM classifications WHERE response_id IN (
                      SELECT response_id FROM survey_responses WHERE invitation_id = ?
                    )
                    """,
                    (invitation_id,),
                )
                con.execute(
                    "DELETE FROM survey_responses WHERE invitation_id = ?",
                    (invitation_id,),
                )
                con.execute(
                    "DELETE FROM survey_deliveries WHERE invitation_id = ?",
                    (invitation_id,),
                )
            con.execute("DELETE FROM survey_invitations WHERE lead_id = ?", (SANDBOX_LEAD,))
            con.execute("DELETE FROM crm_writebacks WHERE lead_id = ?", (SANDBOX_LEAD,))
        return self.ensure_sandbox()

    def _mark_sent(self, invitation: dict[str, Any], now_iso: str) -> None:
        subject, body = self._render(invitation, kind="initial")
        with self.store.connect() as con:
            updated = con.execute(
                """
                UPDATE survey_invitations
                SET status = 'sent', sent_at = ?
                WHERE invitation_id = ? AND status = 'scheduled'
                """,
                (now_iso, invitation["invitation_id"]),
            )
            if updated.rowcount != 1:
                return
            con.execute(
                """
                INSERT INTO survey_deliveries (
                  delivery_id, invitation_id, kind, medium, subject, body, created_at
                ) VALUES (?, ?, 'initial', ?, ?, ?, ?)
                """,
                (
                    new_id("del"),
                    invitation["invitation_id"],
                    invitation["medium"],
                    subject,
                    body,
                    now_iso,
                ),
            )

    def _mark_reminded(self, invitation: dict[str, Any], now_iso: str) -> None:
        subject, body = self._render(invitation, kind="reminder")
        with self.store.connect() as con:
            updated = con.execute(
                """
                UPDATE survey_invitations
                SET status = 'reminded', reminded_at = ?
                WHERE invitation_id = ? AND status = 'sent' AND reminded_at IS NULL
                """,
                (now_iso, invitation["invitation_id"]),
            )
            if updated.rowcount != 1:
                return
            con.execute(
                """
                INSERT INTO survey_deliveries (
                  delivery_id, invitation_id, kind, medium, subject, body, created_at
                ) VALUES (?, ?, 'reminder', ?, ?, ?, ?)
                """,
                (
                    new_id("del"),
                    invitation["invitation_id"],
                    invitation["medium"],
                    subject,
                    body,
                    now_iso,
                ),
            )

    def _render(self, invitation: dict[str, Any], kind: str) -> tuple[str, str]:
        url = self.survey_url(invitation["token"])
        if kind == "reminder":
            subject = "Still curious — one line is enough"
            text = (
                "Quick nudge. If you have ten seconds: how did you hear about us? "
                f"A podcast, a Slack, a person. {url}"
            )
        else:
            subject = "How did you hear about us?"
            text = (
                "Thanks for the signup. One line on how you heard about us helps us "
                f"see the channels analytics files under Direct. {url}"
            )
        if invitation["medium"] == "slack":
            text = json.dumps(slack_payload(invitation["token"]))
        return subject, text

    def _invitation_body(
        self, invitation: dict[str, Any], *, created: bool, deduped: bool
    ) -> dict[str, Any]:
        return {
            "invitation_id": invitation["invitation_id"],
            "lead_id": invitation["lead_id"],
            "medium": invitation["medium"],
            "status": invitation["status"],
            "token": invitation["token"],
            "survey_url": self.survey_url(invitation["token"]),
            "scheduled_at": invitation["scheduled_at"],
            "sent_at": invitation["sent_at"],
            "reminded_at": invitation["reminded_at"],
            "created": created,
            "deduped": deduped,
            "replayed": False,
            "slack_payload": slack_payload(invitation["token"])
            if invitation["medium"] == "slack"
            else None,
        }

    def _require_invitation(self, invitation_id: str) -> dict[str, Any]:
        row = self.store.fetchone(
            "SELECT * FROM survey_invitations WHERE invitation_id = ?",
            (invitation_id,),
        )
        if row is None:
            raise InvalidToken()
        return row

    def _remember(self, scope: str, key: str | None, body: dict[str, Any]) -> None:
        if not key:
            return
        self.store.execute(
            """
            INSERT OR REPLACE INTO idempotency_keys (scope, idempotency_key, body_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (scope, key, json.dumps(body), to_iso(self.clock.now())),
        )


def delivery_is_due(sent_at: str, now_iso: str, delay_seconds: int) -> bool:
    return from_iso(sent_at) + timedelta(seconds=delay_seconds) <= from_iso(now_iso)

"""Write normalized attribution back to CRM custom properties.

Mock is the default and the only path `make demo` uses. HubSpot and Salesforce
builders are real HTTP calls, used when a token is configured. Missing
credentials fall back to the local log instead of pretending a push happened.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime
from typing import Any

from murmur.clock import to_iso
from murmur.config import Settings
from murmur.db import Store

SELF_REPORTED_SOURCE = "Self_Reported_Source__c"
DARK_SOCIAL_CHANNEL = "Dark_Social_Channel__c"


def crm_properties(channel_group: str, specific_source: str) -> dict[str, str]:
    return {
        SELF_REPORTED_SOURCE: specific_source,
        DARK_SOCIAL_CHANNEL: channel_group,
    }


def hubspot_request(
    base_url: str, lead_id: str, properties: dict[str, str]
) -> tuple[str, dict[str, Any]]:
    # HubSpot contact property names are the same API names the brief specifies.
    url = f"{base_url.rstrip('/')}/crm/v3/objects/contacts/{lead_id}"
    return url, {"properties": properties}


def salesforce_request(
    instance_url: str, lead_id: str, properties: dict[str, str]
) -> tuple[str, dict[str, str]]:
    url = f"{instance_url.rstrip('/')}/services/data/v59.0/sobjects/Lead/{lead_id}"
    return url, dict(properties)


def _post_json(url: str, body: dict[str, Any], headers: dict[str, str]) -> int:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="PATCH",
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            response.read()
            return int(response.status)
    except urllib.error.HTTPError as exc:
        exc.read()
        raise


def classified_leads(store: Store, *, include_sandbox: bool = False) -> list[dict[str, Any]]:
    sandbox = "" if include_sandbox else "WHERE i.is_sandbox = 0"
    return store.fetchall(
        f"""
        SELECT i.lead_id, c.channel_group, c.specific_source, c.verbatim_quote, c.method
        FROM classifications c
        JOIN survey_responses r ON r.response_id = c.response_id
        JOIN survey_invitations i ON i.invitation_id = r.invitation_id
        {sandbox}
        ORDER BY i.lead_id
        """
    )


def write_attributions(
    store: Store,
    settings: Settings,
    *,
    lead_id: str | None = None,
    include_sandbox: bool = False,
    opener: Any = None,
) -> list[dict[str, Any]]:
    """Write every classified lead, or one lead. `opener` is injectable for tests."""
    rows = classified_leads(store, include_sandbox=include_sandbox or lead_id is not None)
    if lead_id is not None:
        rows = [row for row in rows if row["lead_id"] == lead_id]
    results: list[dict[str, Any]] = []
    for row in rows:
        properties = crm_properties(row["channel_group"], row["specific_source"])
        status, provider, payload = _deliver(settings, row["lead_id"], properties, opener)
        record = {
            "writeback_id": f"wb_{uuid.uuid4().hex[:12]}",
            "lead_id": row["lead_id"],
            "provider": provider,
            "self_reported_source": properties[SELF_REPORTED_SOURCE],
            "dark_social_channel": properties[DARK_SOCIAL_CHANNEL],
            "status": status,
            "payload": payload,
        }
        store.execute("DELETE FROM crm_writebacks WHERE lead_id = ?", (row["lead_id"],))
        store.execute(
            """
            INSERT INTO crm_writebacks (
              writeback_id, lead_id, provider, self_reported_source, dark_social_channel,
              status, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["writeback_id"],
                record["lead_id"],
                record["provider"],
                record["self_reported_source"],
                record["dark_social_channel"],
                record["status"],
                json.dumps(payload),
                to_iso(datetime.now(UTC)),
            ),
        )
        results.append(record)
    return results


def _deliver(
    settings: Settings,
    lead_id: str,
    properties: dict[str, str],
    opener: Any,
) -> tuple[str, str, dict[str, Any]]:
    provider = settings.crm_provider
    # A selected provider with no token must not look like a successful push.
    if provider == "hubspot" and settings.hubspot_token:
        url, body = hubspot_request(settings.hubspot_base_url, lead_id, properties)
        _send(
            url,
            body,
            {
                "Authorization": f"Bearer {settings.hubspot_token}",
                "Content-Type": "application/json",
            },
            opener,
        )
        return "pushed", "hubspot", {"url": url, "body": body}
    if provider == "salesforce" and settings.salesforce_token and settings.salesforce_instance_url:
        url, body = salesforce_request(settings.salesforce_instance_url, lead_id, properties)
        _send(
            url,
            body,
            {
                "Authorization": f"Bearer {settings.salesforce_token}",
                "Content-Type": "application/json",
            },
            opener,
        )
        return "pushed", "salesforce", {"url": url, "body": body}
    status = "mock" if provider == "mock" else "mock_fallback"
    return status, "mock", {"properties": properties, "requested_provider": provider}


def _send(url: str, body: dict[str, Any], headers: dict[str, str], opener: Any) -> None:
    if opener is not None:
        opener(url, body, headers)
        return
    _post_json(url, body, headers)

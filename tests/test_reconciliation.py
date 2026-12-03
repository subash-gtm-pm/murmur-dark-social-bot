from pathlib import Path

from tests.conftest import make_settings

from murmur.classify.rules import RulesClassifier
from murmur.clock import FrozenClock
from murmur.crm.seed import AS_OF, build_book
from murmur.crm.writeback import (
    DARK_SOCIAL_CHANNEL,
    SELF_REPORTED_SOURCE,
    hubspot_request,
    salesforce_request,
    write_attributions,
)
from murmur.db import Store
from murmur.survey.service import SurveyService
from murmur.warehouse.runner import SQL_DIR, query_mart, rebuild_warehouse


def _insert_answered(
    store: Store,
    *,
    lead_id: str,
    account_name: str,
    software: str,
    channel: str,
    source: str,
    stage: str,
    amount: float,
    is_won: int,
    is_closed: int,
    status: str = "responded",
) -> None:
    account_id = f"acct_{lead_id}"
    store.execute(
        """
        INSERT INTO crm_accounts (account_id, name, segment, industry, employee_count, is_sandbox)
        VALUES (?, ?, 'mid_market', 'Software', 400, 0)
        """,
        (account_id, account_name),
    )
    store.execute(
        """
        INSERT INTO crm_contacts (contact_id, account_id, full_name, email, title, is_sandbox)
        VALUES (?, ?, 'Buyer', 'buyer@example.test', 'VP', 0)
        """,
        (f"ctc_{lead_id}", account_id),
    )
    store.execute(
        """
        INSERT INTO crm_leads (
          lead_id, account_id, contact_id, trigger_event, created_at,
          utm_source, utm_medium, utm_campaign, last_touch_channel, last_touch_detail,
          sim_latent_channel, is_sandbox
        ) VALUES (?, ?, ?, 'demo_booked', '2026-05-01T00:00:00Z',
                  'x', 'y', 'z', ?, 'detail', 'should-not-leak', 0)
        """,
        (lead_id, account_id, f"ctc_{lead_id}", software),
    )
    if amount:
        store.execute(
            """
            INSERT INTO crm_opportunities (
              opportunity_id, account_id, lead_id, name, stage, amount_arr,
              created_at, closed_at, is_won, is_closed, is_sandbox
            ) VALUES (?, ?, ?, 'Opp', ?, ?, '2026-05-02T00:00:00Z',
                      '2026-06-01T00:00:00Z', ?, ?, 0)
            """,
            (f"opp_{lead_id}", account_id, lead_id, stage, amount, is_won, is_closed),
        )
    invitation_id = f"inv_{lead_id}"
    store.execute(
        """
        INSERT INTO survey_invitations (
          invitation_id, lead_id, account_id, contact_id, trigger_event, medium,
          token, status, scheduled_at, sent_at, reminded_at, responded_at, is_sandbox
        ) VALUES (?, ?, ?, ?, 'demo_booked', 'web', ?, ?, '2026-05-01T00:00:00Z',
                  '2026-05-01T00:00:00Z', ?, ?, 0)
        """,
        (
            invitation_id,
            lead_id,
            account_id,
            f"ctc_{lead_id}",
            f"token_{lead_id}",
            status,
            "2026-05-04T00:00:00Z" if status == "reminded" else None,
            "2026-05-02T00:00:00Z" if status == "responded" else None,
        ),
    )
    if status != "responded":
        return
    store.execute(
        """
        INSERT INTO survey_responses (
          response_id, invitation_id, submitted_via, raw_text, scrubbed_text, created_at
        ) VALUES (?, ?, 'web_embed', 'answer', 'answer', '2026-05-02T00:00:00Z')
        """,
        (f"rsp_{lead_id}", invitation_id),
    )
    store.execute(
        """
        INSERT INTO classifications (
          classification_id, response_id, channel_group, specific_source, confidence,
          verbatim_quote, method, evidence, created_at
        ) VALUES (?, ?, ?, ?, 0.9, 'answer', 'rules', 'test', '2026-05-02T00:00:00Z')
        """,
        (f"cls_{lead_id}", f"rsp_{lead_id}", channel, source),
    )


def test_marts_reconcile_a_known_book(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    store = Store(settings.sqlite_path)
    _insert_answered(
        store,
        lead_id="l1",
        account_name="Marble",
        software="direct",
        channel="podcast",
        source="Lenny's Podcast",
        stage="closed_won",
        amount=30000,
        is_won=1,
        is_closed=1,
    )
    _insert_answered(
        store,
        lead_id="l2",
        account_name="Copper",
        software="direct",
        channel="private_community",
        source="Pavilion",
        stage="closed_lost",
        amount=20000,
        is_won=0,
        is_closed=1,
    )
    _insert_answered(
        store,
        lead_id="l3",
        account_name="Sable",
        software="paid_search",
        channel="paid_search",
        source="Google Ads",
        stage="closed_won",
        amount=10000,
        is_won=1,
        is_closed=1,
    )
    _insert_answered(
        store,
        lead_id="l4",
        account_name="Harbor",
        software="outbound",
        channel="peer_referral",
        source="peer at Stripe",
        stage="closed_won",
        amount=50000,
        is_won=1,
        is_closed=1,
    )
    _insert_answered(
        store,
        lead_id="l5",
        account_name="Lark",
        software="organic_search",
        channel="podcast",
        source="20VC",
        stage="evaluation",
        amount=40000,
        is_won=0,
        is_closed=0,
    )
    _insert_answered(
        store,
        lead_id="l6",
        account_name="Wren",
        software="direct",
        channel="",
        source="",
        stage="",
        amount=0,
        is_won=0,
        is_closed=0,
        status="reminded",
    )
    rebuild_warehouse(settings)
    economics = {row["family"]: row for row in query_mart(settings, "mart_channel_economics")}
    assert float(economics["dark_social"]["won_arr"]) == 80000
    assert float(economics["dark_social"]["open_pipeline"]) == 40000
    assert float(economics["dark_social"]["win_rate"]) == pytest_ratio(2, 3)
    assert float(economics["dark_social"]["acv"]) == 40000
    assert float(economics["paid"]["won_arr"]) == 10000
    assert "outbound" not in economics

    software = {row["family"]: row for row in query_mart(settings, "mart_software_economics")}
    assert float(software["outbound"]["won_arr"]) == 50000
    assert float(software["direct_organic"]["won_arr"]) == 30000

    hidden = query_mart(settings, "mart_hidden_dark_social")[0]
    assert float(hidden["won_arr"]) == 30000
    assert float(hidden["open_pipeline"]) == 40000
    assert int(hidden["opportunities"]) == 3

    matrix = query_mart(settings, "mart_mismatch_matrix")
    direct_podcast = next(
        row
        for row in matrix
        if row["software_channel"] == "direct" and row["self_reported_channel"] == "podcast"
    )
    assert int(direct_podcast["responses"]) == 1
    assert float(direct_podcast["won_arr"]) == 30000

    funnel = query_mart(settings, "mart_survey_funnel")[0]
    assert int(funnel["sent"]) == 6
    assert int(funnel["responded"]) == 5
    assert int(funnel["reminded"]) == 1
    assert float(funnel["response_rate"]) == pytest_ratio(5, 6)

    hybrid_columns = set(query_mart(settings, "mart_hybrid_opportunities")[0])
    assert "sim_latent_channel" not in hybrid_columns
    for path in SQL_DIR.glob("*.sql"):
        sql = path.read_text(encoding="utf-8")
        assert "sim_latent" not in sql


def test_seeded_book_recovers_labels_and_beats_paid(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    store = Store(settings.sqlite_path)
    service = SurveyService(store, settings, RulesClassifier(), FrozenClock(AS_OF))
    build_book(service, account_count=220, seed=11, as_of=AS_OF)
    rebuild_warehouse(settings)
    write_attributions(store, settings)
    from murmur.reporting import summarize

    report = summarize(settings)
    assert report["generator_qa"]["channel_recovery"] == 1
    assert report["generator_qa"]["source_recovery"] == 1
    assert report["responses"] == report["writebacks"]
    dark = report["families"]["dark_social"]
    paid = report["families"]["paid"]
    outbound = report["families"]["outbound"]
    assert dark["won_arr"] > paid["won_arr"]
    assert dark["win_rate"] > paid["win_rate"]
    assert outbound["won_arr"] > 0
    assert paid["won_arr"] > 0
    assert report["hidden_in_direct_or_organic"]["won_arr"] > 0
    assert 0.35 < report["response_rate"] < 0.75
    reminders = store.fetchone(
        """
        SELECT COUNT(*) AS n FROM (
          SELECT invitation_id FROM survey_deliveries
          WHERE kind = 'reminder' GROUP BY invitation_id HAVING COUNT(*) > 1
        )
        """
    )
    assert reminders["n"] == 0


def test_crm_writeback_properties_and_hubspot_body(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    store = Store(settings.sqlite_path)
    _insert_answered(
        store,
        lead_id="l1",
        account_name="Marble",
        software="direct",
        channel="podcast",
        source="Lenny's Podcast",
        stage="closed_won",
        amount=30000,
        is_won=1,
        is_closed=1,
    )
    written = write_attributions(store, settings)
    assert written[0]["status"] == "mock"
    assert written[0]["self_reported_source"] == "Lenny's Podcast"
    assert written[0]["dark_social_channel"] == "podcast"
    assert written[0]["payload"]["properties"][SELF_REPORTED_SOURCE] == "Lenny's Podcast"
    assert written[0]["payload"]["properties"][DARK_SOCIAL_CHANNEL] == "podcast"
    again = write_attributions(store, settings)
    assert len(again) == 1
    assert store.fetchone("SELECT COUNT(*) AS n FROM crm_writebacks")["n"] == 1

    settings.crm_provider = "hubspot"
    settings.hubspot_token = "hub-token"
    captured: dict[str, object] = {}

    def opener(url: str, body: dict, headers: dict) -> None:
        captured["url"] = url
        captured["body"] = body
        captured["headers"] = headers

    pushed = write_attributions(store, settings, opener=opener)
    assert pushed[0]["status"] == "pushed"
    assert pushed[0]["provider"] == "hubspot"
    assert captured["url"] == "https://api.hubapi.com/crm/v3/objects/contacts/l1"
    assert captured["body"]["properties"][SELF_REPORTED_SOURCE] == "Lenny's Podcast"
    url, body = salesforce_request(
        "https://example.my.salesforce.com",
        "l1",
        {"Self_Reported_Source__c": "Lenny's Podcast", "Dark_Social_Channel__c": "podcast"},
    )
    assert url.endswith("/sobjects/Lead/l1")
    assert body[DARK_SOCIAL_CHANNEL] == "podcast"
    hub_url, hub_body = hubspot_request("https://api.hubapi.com", "l1", body)
    assert hub_url.endswith("/contacts/l1")
    assert SELF_REPORTED_SOURCE in hub_body["properties"]

    settings.hubspot_token = ""
    fallback = write_attributions(store, settings)
    assert fallback[0]["status"] == "mock_fallback"


def pytest_ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator

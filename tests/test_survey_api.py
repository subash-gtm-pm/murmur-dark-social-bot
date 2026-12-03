from fastapi.testclient import TestClient
from tests.conftest import hook, insert_lead, make_settings

from murmur.api import create_app
from murmur.rate_limit import RateLimiter


def test_intake_submit_idempotency_and_pii(client: TestClient) -> None:
    insert_lead(client.app.state.store)
    first = client.post(
        "/v1/events",
        headers={**hook(), "Idempotency-Key": "evt-1"},
        json={"event_type": "demo_booked", "lead_id": "lead_test", "medium": "email"},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["created"] is True
    assert body["survey_url"].startswith("http://test/s/")

    replay = client.post(
        "/v1/events",
        headers={**hook(), "Idempotency-Key": "evt-1"},
        json={"event_type": "demo_booked", "lead_id": "lead_test", "medium": "email"},
    )
    assert replay.status_code == 200
    assert replay.json()["replayed"] is True
    assert replay.json()["invitation_id"] == body["invitation_id"]
    assert client.app.state.store.fetchone("SELECT COUNT(*) AS n FROM survey_invitations")["n"] == 1

    missing = client.post("/v1/events", json={"event_type": "signup", "lead_id": "lead_test"})
    assert missing.status_code == 401

    page = client.get(f"/s/{body['token']}")
    assert page.status_code == 200
    assert "How did you hear about us?" in page.text

    answer = "email ada@example.com — heard your CEO on Lenny's podcast"
    submitted = client.post(
        f"/v1/surveys/{body['token']}/responses",
        headers={"Idempotency-Key": "rsp-1"},
        json={"answer": answer, "submitted_via": "email_link"},
    )
    assert submitted.status_code == 200
    payload = submitted.json()
    assert payload["channel_group"] == "podcast"
    assert payload["specific_source"] == "Lenny's Podcast"
    assert "ada@example.com" not in payload["verbatim_quote"]
    stored = client.app.state.store.fetchone("SELECT raw_text, scrubbed_text FROM survey_responses")
    assert stored is not None
    assert "ada@example.com" in stored["raw_text"]
    assert "ada@example.com" not in stored["scrubbed_text"]

    again = client.post(
        f"/v1/surveys/{body['token']}/responses",
        headers={"Idempotency-Key": "rsp-1"},
        json={"answer": answer, "submitted_via": "email_link"},
    )
    assert again.status_code == 200
    assert again.json()["replayed"] is True
    assert again.json()["response_id"] == payload["response_id"]
    assert client.app.state.store.fetchone("SELECT COUNT(*) AS n FROM survey_responses")["n"] == 1

    duplicate = client.post(
        f"/v1/surveys/{body['token']}/responses",
        json={"answer": "a different answer from a friend"},
    )
    assert duplicate.status_code == 409

    bad = client.get("/s/not-a-real-token")
    assert bad.status_code == 403


def test_delay_one_reminder_and_slack(client: TestClient, clock) -> None:
    client.app.state.settings.survey_delay_seconds = 3600
    client.app.state.settings.reminder_delay_seconds = 86_400
    insert_lead(client.app.state.store, "lead_slack", contact_id="ctc_slack")
    created = client.post(
        "/v1/events",
        headers=hook(),
        json={"event_type": "signup", "lead_id": "lead_slack", "medium": "slack"},
    )
    token = created.json()["token"]
    assert created.json()["slack_payload"]["private_metadata"] == token

    early = client.post("/v1/jobs/dispatch", headers=hook())
    assert early.json() == {"sent": [], "reminded": []}
    status = client.app.state.store.fetchone(
        "SELECT status FROM survey_invitations WHERE lead_id = ?", ("lead_slack",)
    )
    assert status["status"] == "scheduled"

    clock.advance(3600)
    sent = client.post("/v1/jobs/dispatch", headers=hook())
    assert len(sent.json()["sent"]) == 1
    assert sent.json()["reminded"] == []

    clock.advance(86_400)
    reminded = client.post("/v1/jobs/dispatch", headers=hook())
    assert len(reminded.json()["reminded"]) == 1
    again = client.post("/v1/jobs/dispatch", headers=hook())
    assert again.json()["reminded"] == []
    deliveries = client.app.state.store.fetchall("SELECT kind FROM survey_deliveries ORDER BY kind")
    assert [row["kind"] for row in deliveries] == ["initial", "reminder"]

    slack = client.post(
        "/v1/slack/interactions",
        json={"token": token, "answer": "a VP in Pavilion Slack recommended you"},
    )
    assert slack.status_code == 200
    assert slack.json()["channel_group"] == "private_community"
    assert slack.json()["specific_source"] == "Pavilion"
    funnel = client.get("/v1/funnel").json()
    assert funnel["sent"] == 1
    assert funnel["responded"] == 1
    assert funnel["reminded"] == 1
    assert funnel["response_rate"] == 1


def test_rate_limit_and_widget(tmp_path) -> None:
    settings = make_settings(tmp_path, rate_limit_per_minute=2)
    application = create_app(settings, limiter=RateLimiter(2))
    local = TestClient(application)
    assert local.post("/v1/classify", json={"text": "word of mouth"}).status_code == 200
    assert local.post("/v1/classify", json={"text": "word of mouth"}).status_code == 200
    blocked = local.post("/v1/classify", json={"text": "word of mouth"})
    assert blocked.status_code == 429
    script = local.get("/widget.js")
    assert script.status_code == 200
    assert "data-token" in script.text
    home = local.get("/")
    assert "Dark social attribution" in home.text


def test_form_post_renders_the_classification(client: TestClient) -> None:
    insert_lead(client.app.state.store, "lead_form", contact_id="ctc_form")
    created = client.post(
        "/v1/events",
        headers=hook(),
        json={"event_type": "demo_booked", "lead_id": "lead_form", "medium": "web"},
    )
    client.post("/v1/jobs/dispatch", headers=hook())
    token = created.json()["token"]
    response = client.post(f"/s/{token}", data={"answer": "friend from Stripe DM'd me"})
    assert response.status_code == 200
    assert "peer at Stripe" in response.text
    assert "peer_referral" in response.text

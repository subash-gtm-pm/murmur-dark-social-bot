"""HTTP surface: webhook intake, web embed, signed email link, Slack payload."""

from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import FastAPI, Form, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response

from murmur import __version__
from murmur.classify import build_classifier
from murmur.classify.llm import LLMClassifier
from murmur.clock import Clock
from murmur.config import Settings, load_settings
from murmur.crm.writeback import write_attributions
from murmur.db import Store
from murmur.errors import InvalidToken, SurveyError, WarehouseMissing
from murmur.pages import WIDGET_JS, home_page, invalid_page, survey_form, thank_you
from murmur.rate_limit import RateLimiter
from murmur.survey.service import SurveyService, parse_slack_submission
from murmur.warehouse.runner import MARTS, query_mart


def create_app(
    settings: Settings | None = None,
    clock: Clock | None = None,
    limiter: RateLimiter | None = None,
) -> FastAPI:
    active = settings or load_settings()
    store = Store(active.sqlite_path)
    service = SurveyService(store, active, build_classifier(active), clock or Clock())
    app = FastAPI(
        title="Murmur",
        version=__version__,
        summary="Dark social attribution survey API",
        description=(
            "Accepts signup and demo-booked events, serves a one-question survey, "
            "and stores a normalized channel beside the CRM lead. "
            "The default process is offline: rules classifier, mock CRM."
        ),
        # FastAPI 0.165 turns on OpenTelemetry by default. opentelemetry-api 1.46
        # made LoggerProvider.get_logger keyword-only, and FastAPI still calls it
        # positionally, which crashes every request. This service does not export
        # traces; leave telemetry off until that pair is compatible.
        telemetry={"tracing": False, "metrics": False, "logs": False},
    )
    origins = [item.strip() for item in active.cors_origins.split(",") if item.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins or ["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = active
    app.state.store = store
    app.state.service = service
    app.state.limiter = limiter or RateLimiter(active.rate_limit_per_minute)

    @app.exception_handler(SurveyError)
    async def on_survey_error(request: Request, exc: SurveyError) -> Response:
        if isinstance(exc, InvalidToken) and request.url.path.startswith("/s/"):
            return HTMLResponse(invalid_page(), status_code=exc.status)
        if request.url.path.startswith("/s/") or request.url.path.startswith("/preview"):
            token = request.url.path.rstrip("/").split("/")[-1]
            page = survey_form(
                token, error=str(exc), sandbox=request.url.path.startswith("/preview")
            )
            return HTMLResponse(page, status_code=exc.status)
        return JSONResponse({"error": exc.code, "message": str(exc)}, status_code=exc.status)

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return home_page(dashboard_url=active.dashboard_url)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "murmur",
            "version": __version__,
            "classifier": active.classifier,
            "llm_provider": active.llm_provider,
            "crm": active.crm_provider,
            "synthetic_demo": True,
        }

    @app.get("/widget.js")
    def widget() -> Response:
        return Response(WIDGET_JS, media_type="application/javascript")

    @app.get("/preview", response_class=HTMLResponse)
    def preview() -> str:
        body = service.ensure_sandbox()
        service.dispatch_due()
        invitation = service.invitation_from_token(body["token"])
        if invitation["status"] == "responded":
            row = store.fetchone(
                """
                SELECT c.channel_group, c.specific_source
                FROM classifications c
                JOIN survey_responses r ON r.response_id = c.response_id
                WHERE r.invitation_id = ?
                """,
                (invitation["invitation_id"],),
            )
            channel = row["channel_group"] if row else "saved"
            source = row["specific_source"] if row else "saved"
            return thank_you(channel, source)
        return survey_form(body["token"], sandbox=True)

    @app.post("/preview/reset")
    def preview_reset() -> dict[str, Any]:
        _limit_or_raise(app)
        body = service.reset_sandbox()
        service.dispatch_due()
        return {"status": "reset", "survey_url": body["survey_url"]}

    @app.get("/s/{token}", response_class=HTMLResponse)
    def survey_page(token: str) -> str:
        invitation = service.invitation_from_token(token)
        if invitation["status"] == "responded":
            row = store.fetchone(
                """
                SELECT c.channel_group, c.specific_source
                FROM classifications c
                JOIN survey_responses r ON r.response_id = c.response_id
                WHERE r.invitation_id = ?
                """,
                (invitation["invitation_id"],),
            )
            return thank_you(
                row["channel_group"] if row else "saved",
                row["specific_source"] if row else "saved",
            )
        return survey_form(token, sandbox=bool(invitation["is_sandbox"]))

    @app.post("/s/{token}", response_class=HTMLResponse)
    def survey_submit(token: str, request: Request, answer: str = Form(...)) -> HTMLResponse:
        _limit(request)
        invitation = service.invitation_from_token(token)
        via = "email_link" if invitation["medium"] == "email" else "web_embed"
        result = service.submit_response(token, answer, via, request.headers.get("Idempotency-Key"))
        return HTMLResponse(thank_you(str(result["channel_group"]), str(result["specific_source"])))

    @app.post("/v1/events")
    async def events(request: Request) -> dict[str, Any]:
        _limit(request)
        _webhook(request)
        payload = await request.json()
        event_type = payload.get("event_type")
        lead_id = payload.get("lead_id")
        if event_type not in {"signup", "demo_booked"} or not lead_id:
            raise SurveyError("invalid_event", "event_type and lead_id are required.", 422)
        medium = payload.get("medium")
        if medium not in {None, "web", "email", "slack"}:
            raise SurveyError("invalid_event", "medium must be web, email, or slack.", 422)
        return service.ingest_event(
            lead_id=str(lead_id),
            event_type=str(event_type),
            medium=medium,
            idempotency_key=request.headers.get("Idempotency-Key"),
        )

    @app.post("/v1/jobs/dispatch")
    def dispatch(request: Request) -> dict[str, Any]:
        _limit(request)
        _webhook(request)
        return service.dispatch_due()

    @app.post("/v1/surveys/{token}/responses")
    async def json_response(token: str, request: Request) -> dict[str, Any]:
        _limit(request)
        payload = await request.json()
        answer = payload.get("answer", "")
        via = payload.get("submitted_via") or "web_embed"
        if via not in {"web_embed", "email_link", "slack"}:
            raise SurveyError("invalid_via", "submitted_via is not a known channel.", 422)
        return service.submit_response(
            token, str(answer), via, request.headers.get("Idempotency-Key")
        )

    @app.post("/v1/slack/payloads")
    async def slack_payloads(request: Request) -> dict[str, Any]:
        _webhook(request)
        payload = await request.json()
        token = str(payload.get("token") or "")
        invitation = service.invitation_from_token(token)
        from murmur.survey.service import slack_payload

        return slack_payload(invitation["token"])

    @app.post("/v1/slack/interactions")
    async def slack_interactions(request: Request) -> dict[str, Any]:
        _limit(request)
        content_type = request.headers.get("content-type", "")
        if "application/x-www-form-urlencoded" in content_type:
            form = await request.form()
            raw = form.get("payload", "{}")
            payload = json.loads(str(raw))
        else:
            payload = await request.json()
        token, answer = parse_slack_submission(payload)
        return service.submit_response(
            token, answer, "slack", request.headers.get("Idempotency-Key")
        )

    @app.post("/v1/classify")
    async def classify(request: Request) -> dict[str, Any]:
        _limit(request)
        needs_secret = (
            isinstance(service.classifier, LLMClassifier) and active.llm_provider != "mock"
        )
        if needs_secret or not active.public_classify:
            _webhook(request)
        payload = await request.json()
        result = service.classifier.classify(str(payload.get("text") or ""))
        return result.as_dict()

    @app.get("/v1/funnel")
    def funnel() -> dict[str, Any]:
        return service.funnel()

    @app.get("/v1/attribution/{mart}")
    def attribution(mart: str) -> dict[str, Any]:
        allowed = {
            "mismatch": "mart_mismatch_matrix",
            "economics": "mart_channel_economics",
            "software": "mart_software_economics",
            "sources": "mart_source_leaderboard",
            "hidden": "mart_hidden_dark_social",
        }
        if mart not in allowed:
            raise SurveyError("unknown_mart", f"Known marts: {', '.join(sorted(allowed))}.", 404)
        try:
            rows = query_mart(active, allowed[mart])
        except WarehouseMissing as exc:
            raise exc
        return {"mart": allowed[mart], "rows": _jsonable(rows)}

    @app.get("/v1/evals/latest")
    def evals() -> dict[str, Any]:
        if not active.eval_report_path.exists():
            raise SurveyError("eval_missing", "No eval report yet. Run make eval.", 409)
        return json.loads(active.eval_report_path.read_text(encoding="utf-8"))

    @app.post("/v1/crm/writeback")
    async def crm_writeback(request: Request) -> dict[str, Any]:
        _limit(request)
        _webhook(request)
        payload: dict[str, Any] = {}
        if request.headers.get("content-type", "").startswith("application/json"):
            payload = await request.json()
        lead_id = payload.get("lead_id")
        rows = write_attributions(
            store,
            active,
            lead_id=str(lead_id) if lead_id else None,
            include_sandbox=bool(lead_id),
        )
        return {"written": len(rows), "results": rows}

    return app


def _limit(request: Request) -> None:
    host = request.client.host if request.client else "unknown"
    if not request.app.state.limiter.allow(host):
        raise SurveyError("rate_limited", "Too many requests. Try again in a minute.", 429)


def _limit_or_raise(app: FastAPI) -> None:
    if not app.state.limiter.allow("preview-reset"):
        raise SurveyError("rate_limited", "Too many requests. Try again in a minute.", 429)


def _webhook(request: Request) -> None:
    presented = request.headers.get("x-murmur-webhook-secret", "")
    expected = request.app.state.settings.webhook_secret
    if not expected or not hmac.compare_digest(presented.encode(), expected.encode()):
        raise SurveyError("unauthorized", "Webhook secret does not match.", 401)


def _jsonable(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []
    for row in rows:
        clean: dict[str, Any] = {}
        for key, value in row.items():
            if isinstance(value, float):
                clean[key] = round(value, 4)
            else:
                try:
                    json.dumps(value)
                    clean[key] = value
                except TypeError:
                    clean[key] = float(value) if value is not None else None
        converted.append(clean)
    return converted


app = create_app()

# Imported for the mart allow-list documentation. Runtime checks use the local map.
_DOC_MARTS = MARTS

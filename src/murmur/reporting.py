"""Measured results from the warehouse. The README quotes this output and nothing else."""

from __future__ import annotations

import json
from typing import Any

from murmur.config import Settings
from murmur.db import Store
from murmur.warehouse.runner import query_mart


def _num(value: Any) -> float:
    if value is None:
        return 0.0
    return round(float(value), 2)


def _rate(value: Any) -> float | None:
    if value is None:
        return None
    return round(float(value), 4)


def money(value: float | None) -> str:
    if value is None:
        return "n/a"
    amount = float(value)
    if abs(amount) >= 1_000_000:
        return f"${amount / 1_000_000:.2f}M"
    return f"${amount:,.0f}"


def percent(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:.1f}%"


def generator_qa(settings: Settings) -> dict[str, Any]:
    store = Store(settings.sqlite_path)
    rows = store.fetchall(
        """
        SELECT l.sim_latent_channel, l.sim_latent_source, c.channel_group, c.specific_source
        FROM crm_leads AS l
        JOIN survey_invitations AS i ON i.lead_id = l.lead_id
        JOIN survey_responses AS r ON r.invitation_id = i.invitation_id
        JOIN classifications AS c ON c.response_id = r.response_id
        WHERE l.is_sandbox = 0 AND l.sim_latent_channel IS NOT NULL
        """
    )
    if not rows:
        return {
            "label": "Generator QA. Not a buyer-accuracy metric.",
            "responses_checked": 0,
            "channel_recovery": None,
            "source_recovery": None,
        }
    channel_hits = sum(row["sim_latent_channel"] == row["channel_group"] for row in rows)
    source_hits = sum(row["sim_latent_source"] == row["specific_source"] for row in rows)
    return {
        "label": (
            "Share of seeded answers whose stored classification matches the "
            "phrase-bank label. Not a measure of accuracy on real buyers."
        ),
        "responses_checked": len(rows),
        "channel_recovery": round(channel_hits / len(rows), 4),
        "source_recovery": round(source_hits / len(rows), 4),
    }


def summarize(settings: Settings, eval_report: dict[str, Any] | None = None) -> dict[str, Any]:
    funnel = query_mart(settings, "mart_survey_funnel")[0]
    economics = query_mart(settings, "mart_channel_economics")
    software = query_mart(settings, "mart_software_economics")
    hidden_rows = query_mart(settings, "mart_hidden_dark_social")
    hidden = hidden_rows[0] if hidden_rows else {}
    sources = query_mart(settings, "mart_source_leaderboard")
    store = Store(settings.sqlite_path)
    accounts = store.fetchone("SELECT COUNT(*) AS n FROM crm_accounts WHERE is_sandbox = 0")
    opportunities = store.fetchone(
        "SELECT COUNT(*) AS n FROM crm_opportunities WHERE is_sandbox = 0"
    )
    writebacks = store.fetchone(
        "SELECT COUNT(*) AS n FROM crm_writebacks WHERE lead_id != 'lead_sandbox'"
    )
    families = {
        row["family"]: {
            "opportunities": int(row["opportunities"] or 0),
            "won": int(row["won"] or 0),
            "lost": int(row["lost"] or 0),
            "closed": int(row["closed"] or 0),
            "win_rate": _rate(row["win_rate"]),
            "won_arr": _num(row["won_arr"]),
            "open_pipeline": _num(row["open_pipeline"]),
            "acv": _rate(row["acv"]) if row["acv"] is not None else None,
        }
        for row in economics
    }
    if eval_report is None and settings.eval_report_path.exists():
        eval_report = json.loads(settings.eval_report_path.read_text(encoding="utf-8"))
    public_eval = None
    if eval_report is not None:
        public_eval = {
            "n": eval_report["n"],
            "accuracy": eval_report["accuracy"],
            "macro_f1": eval_report["macro_f1"],
            "source_accuracy": eval_report["source_accuracy"],
            "passed": eval_report["passed"],
            "thresholds": eval_report["thresholds"],
            "per_class": eval_report["per_class"],
            "miss_count": len(eval_report.get("misses", [])),
        }
    return {
        "product": "Murmur",
        "synthetic": True,
        "seller": "Halcyon",
        "seller_note": "Halcyon is a fictional company. The book is generated, not extracted from a tenant.",
        "as_of": "2026-12-01",
        "seed": settings.demo_seed,
        "classifier": settings.classifier,
        "llm_provider": settings.llm_provider,
        "crm_provider": settings.crm_provider,
        "accounts": int(accounts["n"] if accounts else 0),
        "opportunities": int(opportunities["n"] if opportunities else 0),
        "invitations_sent": int(funnel["sent"] or 0),
        "reminded": int(funnel["reminded"] or 0),
        "responses": int(funnel["responded"] or 0),
        "response_rate": _rate(funnel["response_rate"]),
        "signup_invitations": int(funnel["signup_invitations"] or 0),
        "demo_invitations": int(funnel["demo_invitations"] or 0),
        "families": families,
        "software_families": {
            row["family"]: {
                "won_arr": _num(row["won_arr"]),
                "open_pipeline": _num(row["open_pipeline"]),
                "win_rate": _rate(row["win_rate"]),
                "acv": None if row["acv"] is None else round(float(row["acv"]), 2),
                "opportunities": int(row["opportunities"] or 0),
            }
            for row in software
        },
        "hidden_in_direct_or_organic": {
            "opportunities": int(hidden.get("opportunities") or 0),
            "won": int(hidden.get("won") or 0),
            "won_arr": _num(hidden.get("won_arr")),
            "open_pipeline": _num(hidden.get("open_pipeline")),
        },
        "top_sources": [
            {
                "channel_group": row["channel_group"],
                "specific_source": row["specific_source"],
                "opportunities": int(row["opportunities"] or 0),
                "won": int(row["won"] or 0),
                "won_arr": _num(row["won_arr"]),
                "open_pipeline": _num(row["open_pipeline"]),
                "influenced_arr": _num(row["influenced_arr"]),
            }
            for row in sources[:8]
        ],
        "writebacks": int(writebacks["n"] if writebacks else 0),
        "eval": public_eval,
        "generator_qa": generator_qa(settings),
    }


def format_summary(report: dict[str, Any]) -> str:
    families = report["families"]

    def family_line(name: str) -> str:
        row = families.get(name)
        if not row:
            return f"{name:14} no responder opportunities"
        return (
            f"{name:14} won {money(row['won_arr']):>10}   "
            f"open {money(row['open_pipeline']):>10}   "
            f"win {percent(row['win_rate']):>6}   "
            f"ACV {money(row['acv']):>10}   "
            f"n {row['opportunities']}"
        )

    hidden = report["hidden_in_direct_or_organic"]
    lines = [
        "SYNTHETIC Halcyon book. Not a customer extract.",
        f"as of {report['as_of']}   seed {report['seed']}   classifier {report['classifier']}",
        f"accounts {report['accounts']}   opportunities {report['opportunities']}",
        (
            f"surveys sent {report['invitations_sent']}   "
            f"responded {report['responses']}   "
            f"response rate {percent(report['response_rate'])}   "
            f"reminded {report['reminded']}"
        ),
        "Self-reported cohorts, responder opportunities only:",
        family_line("dark_social"),
        family_line("paid"),
        family_line("outbound"),
        family_line("partner"),
        family_line("other"),
        (
            "Software said Direct or Organic, buyer said dark social: "
            f"{hidden['opportunities']} opportunities, "
            f"closed-won {money(hidden['won_arr'])}, "
            f"open pipeline {money(hidden['open_pipeline'])}"
        ),
        "Top dark-social sources by influenced ARR (closed-won + open pipeline):",
    ]
    for source in report["top_sources"]:
        lines.append(
            f"  {source['specific_source']} ({source['channel_group']})  "
            f"won {money(source['won_arr'])}  open {money(source['open_pipeline'])}"
        )
    evaluation = report.get("eval") or {}
    if evaluation:
        lines.append(
            f"eval n={evaluation['n']} accuracy {evaluation['accuracy']:.3f} "
            f"macro-F1 {evaluation['macro_f1']:.3f} "
            f"source {evaluation['source_accuracy']:.3f} "
            f"{'PASS' if evaluation['passed'] else 'FAIL'}"
        )
    qa = report["generator_qa"]
    lines.append(
        f"generator QA channel recovery {qa['channel_recovery']} "
        f"on {qa['responses_checked']} seeded answers"
    )
    lines.append(
        f"CRM write-backs logged {report['writebacks']} (provider {report['crm_provider']})"
    )
    return "\n".join(lines)

"""Murmur dashboard. Reads the DuckDB marts produced by `make demo`."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from murmur.classify import build_classifier  # noqa: E402
from murmur.clock import Clock  # noqa: E402
from murmur.config import load_settings  # noqa: E402
from murmur.crm.writeback import write_attributions  # noqa: E402
from murmur.db import Store  # noqa: E402
from murmur.reporting import money, percent  # noqa: E402
from murmur.survey.service import SANDBOX_LEAD, SurveyService  # noqa: E402
from murmur.taxonomy import family_of  # noqa: E402
from murmur.warehouse.runner import MARTS, query_mart  # noqa: E402

SOFTWARE_ORDER = (
    "direct",
    "organic_search",
    "paid_search",
    "paid_social",
    "outbound",
    "partner",
    "referral",
)
FAMILY_ORDER = ("dark_social", "paid", "outbound", "partner", "other")
EXAMPLES = {
    "Lenny's podcast": "heard your CEO on Lenny's podcast",
    "Pavilion Slack": "a VP in Pavilion Slack recommended you",
    "Stripe DM": "friend from Stripe DM'd me",
    "Negated ad": "not a podcast person, I googled you",
}


def main() -> None:
    st.set_page_config(page_title="Murmur", layout="wide")
    st.markdown(_css(), unsafe_allow_html=True)
    settings = load_settings()
    if not settings.warehouse_path.exists():
        st.markdown('<p class="kicker">Murmur</p>', unsafe_allow_html=True)
        st.title("No book loaded")
        st.write(
            "From the repo root, run `make demo`. That builds the synthetic Halcyon CRM, "
            "classifies the survey answers, and writes the marts this screen reads."
        )
        return

    tables = _load(str(settings.warehouse_path), settings.warehouse_path.stat().st_mtime)
    results = {}
    if settings.results_path.exists():
        results = json.loads(settings.results_path.read_text(encoding="utf-8"))
    funnel = tables["mart_survey_funnel"][0]
    hidden = tables["mart_hidden_dark_social"][0] if tables["mart_hidden_dark_social"] else {}
    economics = {row["family"]: row for row in tables["mart_channel_economics"]}
    dark_social = economics.get("dark_social", {})

    st.markdown(
        '<p class="kicker">Murmur · synthetic Halcyon book · as of 2026-12-01</p>',
        unsafe_allow_html=True,
    )
    st.title("Dark social attribution")
    st.caption(
        "Halcyon is fictional. Every account and dollar below was generated, then measured "
        "from the survey rows and the opportunity table. Open pipeline is not revenue."
    )
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Response rate",
        percent(funnel["response_rate"]),
        f"{int(funnel['responded'])} of {int(funnel['sent'])}",
    )
    c2.metric("Dark social won ARR", money(float(dark_social.get("won_arr") or 0)))
    c3.metric(
        "Hidden in Direct/Organic",
        money(float(hidden.get("won_arr") or 0)),
        f"{int(hidden.get('opportunities') or 0)} deals",
    )
    c4.metric("Reminders sent", str(int(funnel["reminded"])))

    page = st.sidebar.radio(
        "View",
        ("Survey lab", "Mismatch matrix", "Economics", "Sources", "Eval scorecard"),
    )
    st.sidebar.caption("Rules classifier. Mock CRM. Sandbox filings stay out of the marts.")
    if page == "Survey lab":
        _lab(settings, tables["mart_hybrid_opportunities"])
    elif page == "Mismatch matrix":
        _matrix(tables["mart_mismatch_matrix"])
    elif page == "Economics":
        _economics(tables["mart_channel_economics"], tables["mart_software_economics"])
    elif page == "Sources":
        _sources(tables["mart_source_leaderboard"])
    else:
        _eval(settings, results)


def _lab(settings, hybrid: list[dict]) -> None:
    st.subheader("Survey lab")
    st.write(
        "Type the sentence a buyer actually sends after a demo. The rules classifier "
        "returns a channel, a source, and a confidence. The software last-touch on the "
        "deal does not change."
    )
    if "answer" not in st.session_state:
        st.session_state.answer = EXAMPLES["Lenny's podcast"]
    columns = st.columns(len(EXAMPLES))
    for column, (label, text) in zip(columns, EXAMPLES.items(), strict=True):
        if column.button(label, use_container_width=True):
            st.session_state.answer = text
            st.rerun()
    answer = st.text_area("How did you hear about us?", key="answer", height=110)
    if st.button("Classify", type="primary"):
        st.session_state.classified = answer
    text = st.session_state.get("classified", answer)
    result = build_classifier(settings).classify(text)
    family = family_of(result.channel_group)
    left, right = st.columns((1, 1))
    with left:
        st.markdown(
            f"""
            <div class="card">
              <p class="kicker">{family.replace("_", " ")}</p>
              <h2>{result.channel_group}</h2>
              <p>{result.specific_source}</p>
              <p class="muted">Confidence {result.confidence:.2f} · {result.method}</p>
              <p class="muted">{result.evidence}</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    deals = [row for row in hybrid if row.get("opportunity_id")]
    deals.sort(key=lambda row: (row["software_channel"] != "direct", row["account_name"]))
    with right:
        if not deals:
            st.info("No opportunities in the book.")
        else:
            labels = {
                row["opportunity_id"]: (
                    f"{row['account_name']} · software {row['software_channel']} · {money(row['amount_arr'])}"
                )
                for row in deals
            }
            chosen = st.selectbox(
                "Map onto an opportunity", list(labels), format_func=lambda key: labels[key]
            )
            deal = next(row for row in deals if row["opportunity_id"] == chosen)
            st.markdown(
                f"""
                <div class="card">
                  <p class="kicker">Impact preview</p>
                  <p>Software last touch stays <strong>{deal["software_channel"]}</strong>.</p>
                  <p>This answer would file the {money(deal["amount_arr"])} {deal["stage"]} deal
                  as <strong>{result.channel_group}</strong> / {result.specific_source}.</p>
                  <p class="muted">The seeded marts do not change. This is a projection.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
    st.divider()
    st.write(
        "File the same sentence on the sandbox lead. It is excluded from the marts (`is_sandbox = 1`)."
    )
    if st.button("File on the sandbox lead"):
        service = SurveyService(
            Store(settings.sqlite_path), settings, build_classifier(settings), Clock()
        )
        service.reset_sandbox()
        service.dispatch_due()
        invitation = service.store.fetchone(
            "SELECT token FROM survey_invitations WHERE lead_id = ?",
            (SANDBOX_LEAD,),
        )
        filed = service.submit_response(invitation["token"], text, "web_embed", None)
        written = write_attributions(
            service.store, settings, lead_id=SANDBOX_LEAD, include_sandbox=True
        )
        st.success(
            f"Stored {filed['channel_group']} / {filed['specific_source']}. "
            f"CRM {written[0]['status']}: "
            f"Self_Reported_Source__c = {written[0]['self_reported_source']}, "
            f"Dark_Social_Channel__c = {written[0]['dark_social_channel']}."
        )


def _matrix(rows: list[dict]) -> None:
    st.subheader("Software vs self-reported")
    st.write(
        "Rows are what the pixel stored. Columns are what the buyer wrote. "
        "A Direct or Organic row landing in a dark-social column is the gap Murmur exists to count."
    )
    frame = pd.DataFrame(rows)
    if frame.empty:
        st.info("No responses to compare.")
        return
    family = (
        frame.pivot_table(
            index="software_channel",
            columns="self_reported_family",
            values="won_arr",
            aggfunc="sum",
            fill_value=0,
        )
        .reindex(index=[item for item in SOFTWARE_ORDER if item in set(frame["software_channel"])])
        .reindex(
            columns=[item for item in FAMILY_ORDER if item in set(frame["self_reported_family"])]
        )
    )
    st.markdown("**Closed-won ARR by software channel and buyer family**")
    st.markdown(_heat(family), unsafe_allow_html=True)
    st.caption("Highlighted cells: software Direct or Organic, buyer dark social.")
    detail = frame.pivot_table(
        index="software_channel",
        columns="self_reported_channel",
        values="responses",
        aggfunc="sum",
        fill_value=0,
    )
    st.markdown("**Response counts, full taxonomy**")
    st.dataframe(detail.astype(int), use_container_width=True)


def _economics(self_rows: list[dict], software_rows: list[dict]) -> None:
    st.subheader("Win rate, ACV, and won ARR")
    st.write(
        "Cohorts are the buyer's answer, limited to responders who have an opportunity. "
        "Win rate is closed-won divided by closed. ACV is the average closed-won amount."
    )
    frame = pd.DataFrame(self_rows)
    if frame.empty:
        st.info("No economics yet.")
        return
    show = frame.set_index("family").reindex(
        [item for item in FAMILY_ORDER if item in set(frame["family"])]
    )
    columns = st.columns(len(show))
    for column, (family, row) in zip(columns, show.iterrows(), strict=True):
        column.metric(
            str(family).replace("_", " "), money(row["won_arr"]), percent(row["win_rate"])
        )
        column.caption(
            f"ACV {money(row['acv'])} · open {money(row['open_pipeline'])} · n {int(row['opportunities'])}"
        )
    chart = show["won_arr"].rename("Closed-won ARR")
    st.bar_chart(chart)
    st.markdown("**Same deals, grouped by software family**")
    software = pd.DataFrame(software_rows)
    if not software.empty:
        view = software.copy()
        for key in ("won_arr", "open_pipeline", "acv"):
            view[key] = view[key].map(lambda value: money(None if pd.isna(value) else float(value)))
        view["win_rate"] = software["win_rate"].map(
            lambda value: percent(None if pd.isna(value) else float(value))
        )
        st.dataframe(
            view[["family", "opportunities", "won_arr", "open_pipeline", "win_rate", "acv"]],
            hide_index=True,
            use_container_width=True,
        )
    st.caption(
        "Outbound and paid samples are smaller than dark social. Read the opportunity count next to the rate."
    )


def _sources(rows: list[dict]) -> None:
    st.subheader("Podcasts, communities, and people")
    st.write(
        "Influenced ARR is closed-won plus open pipeline. Use the won column when you mean bookings."
    )
    frame = pd.DataFrame(rows)
    if frame.empty:
        st.info("No dark-social sources on opportunities.")
        return
    _source_table(frame, "Podcasts", frame["channel_group"] == "podcast")
    _source_table(frame, "Private communities", frame["channel_group"] == "private_community")
    _source_table(
        frame,
        "Creators",
        frame["channel_group"].isin(["linkedin_organic", "youtube"])
        & ~frame["specific_source"].isin(["LinkedIn", "YouTube"]),
    )
    with st.expander("All dark-social sources"):
        _source_table(frame, "All", pd.Series(True, index=frame.index))


def _source_table(frame: pd.DataFrame, title: str, mask: pd.Series) -> None:
    subset = frame.loc[mask].sort_values("influenced_arr", ascending=False)
    st.markdown(f"**{title}**")
    if subset.empty:
        st.caption("None in this book.")
        return
    view = subset.copy()
    for key in ("won_arr", "open_pipeline", "influenced_arr"):
        view[key] = view[key].map(lambda value: money(float(value)))
    st.dataframe(
        view[
            [
                "channel_group",
                "specific_source",
                "opportunities",
                "won",
                "won_arr",
                "open_pipeline",
                "influenced_arr",
            ]
        ],
        hide_index=True,
        use_container_width=True,
    )


def _eval(settings, results: dict) -> None:
    st.subheader("Eval scorecard")
    st.write(
        "The gate scores the rules classifier on the labelled fixture set. "
        "It does not call a live model. Generator QA only checks that seeded sentences "
        "were stored under their phrase-bank labels."
    )
    report = None
    if settings.eval_report_path.exists():
        report = json.loads(settings.eval_report_path.read_text(encoding="utf-8"))
    if not report:
        st.info("No eval report. Run `make eval`.")
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Accuracy", f"{report['accuracy']:.3f}", f"gate {report['thresholds']['min_accuracy']:.2f}"
    )
    c2.metric(
        "Macro-F1", f"{report['macro_f1']:.3f}", f"gate {report['thresholds']['min_macro_f1']:.2f}"
    )
    c3.metric("Source accuracy", f"{report['source_accuracy']:.3f}")
    c4.metric("Gate", "PASS" if report["passed"] else "FAIL", f"n {report['n']}")
    st.dataframe(pd.DataFrame(report["per_class"]), hide_index=True, use_container_width=True)
    misses = report.get("misses") or []
    if misses:
        st.warning(f"{len(misses)} fixture misses")
        st.dataframe(pd.DataFrame(misses), hide_index=True, use_container_width=True)
    else:
        st.caption("No misses on the current fixture set.")
    qa = results.get("generator_qa")
    if qa:
        st.caption(
            f"Generator QA channel recovery {qa['channel_recovery']} "
            f"on {qa['responses_checked']} seeded answers. Not a buyer-accuracy number."
        )


def _heat(frame: pd.DataFrame) -> str:
    if frame.empty:
        return ""
    peak = float(frame.to_numpy().max() or 1)
    header = "".join(f"<th>{column}</th>" for column in frame.columns)
    body = []
    for index, row in frame.iterrows():
        cells = []
        for column, value in row.items():
            amount = float(value)
            ratio = amount / peak if peak else 0
            highlight = str(index) in {"direct", "organic_search"} and str(column) == "dark_social"
            color = (
                f"rgba(154, 52, 18, {0.18 + 0.7 * ratio})"
                if highlight
                else f"rgba(28, 25, 21, {0.04 + 0.2 * ratio})"
            )
            cells.append(f'<td style="background:{color}">{money(amount)}</td>')
        body.append(f"<tr><th>{index}</th>{''.join(cells)}</tr>")
    return f'<table class="heat"><thead><tr><th></th>{header}</tr></thead><tbody>{"".join(body)}</tbody></table>'


@st.cache_data(show_spinner=False)
def _load(path: str, _mtime: float) -> dict[str, list[dict]]:
    from pathlib import Path as PathLib

    from murmur.config import Settings

    settings = Settings(data_dir=PathLib(path).parent)
    return {name: query_mart(settings, name) for name in MARTS}


def _css() -> str:
    return """
    <style>
      .kicker { letter-spacing: 0.08em; text-transform: uppercase; color: #9a3412; font-size: 12px; margin-bottom: 0; }
      .card { background: #fffdf8; border: 1px solid #e3d7c4; border-radius: 12px; padding: 16px 18px; }
      .muted { color: #5e564c; }
      h2 { margin: 0 0 6px; font-family: Georgia, Palatino, serif; font-weight: 500; }
      table.heat { border-collapse: collapse; width: 100%; font-size: 14px; }
      table.heat th, table.heat td { border: 1px solid #e3d7c4; padding: 8px 10px; text-align: right; }
      table.heat th { text-align: left; background: #fffdf8; }
    </style>
    """


main()

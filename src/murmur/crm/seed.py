"""Synthetic Halcyon CRM.

Halcyon is fictional. Every account, person, and dollar in this book is generated.
`sim_latent_channel` is the sentence's labelled intent. Warehouse SQL does not
read it. Phrases come from the labelled fixture bank so a rules regression fails
the generator QA check as well as the eval gate. The business measures are still
computed only from stored classifications and opportunity amounts.
"""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from murmur.clock import FrozenClock, to_iso
from murmur.eval.harness import load_fixtures
from murmur.survey.service import SurveyService

AS_OF = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)

SOFTWARE_WEIGHTS: dict[str, int] = {
    "direct": 32,
    "organic_search": 14,
    "paid_search": 18,
    "paid_social": 10,
    "outbound": 16,
    "partner": 6,
    "referral": 4,
}

# Integer weights. Each row sums to 100.
LATENT_GIVEN_SOFTWARE: dict[str, dict[str, int]] = {
    "direct": {
        "podcast": 22,
        "private_community": 16,
        "peer_referral": 18,
        "linkedin_organic": 10,
        "newsletter": 5,
        "event_offline": 4,
        "youtube": 3,
        "review_site": 2,
        "analyst": 2,
        "dark_social_other": 6,
        "organic_search": 4,
        "direct": 8,
    },
    "organic_search": {
        "organic_search": 30,
        "podcast": 16,
        "peer_referral": 12,
        "private_community": 10,
        "linkedin_organic": 8,
        "newsletter": 5,
        "youtube": 4,
        "review_site": 4,
        "dark_social_other": 4,
        "direct": 4,
        "analyst": 3,
    },
    "paid_search": {
        "paid_search": 62,
        "podcast": 10,
        "organic_search": 10,
        "peer_referral": 8,
        "private_community": 4,
        "dark_social_other": 6,
    },
    "paid_social": {
        "paid_social": 58,
        "linkedin_organic": 18,
        "podcast": 8,
        "private_community": 8,
        "youtube": 4,
        "dark_social_other": 4,
    },
    "outbound": {
        "outbound": 50,
        "podcast": 12,
        "peer_referral": 14,
        "private_community": 12,
        "linkedin_organic": 6,
        "event_offline": 6,
    },
    "partner": {
        "partner": 72,
        "peer_referral": 16,
        "event_offline": 12,
    },
    "referral": {
        "peer_referral": 78,
        "private_community": 22,
    },
}

WIN_RATE: dict[str, float] = {
    "peer_referral": 0.48,
    "private_community": 0.40,
    "partner": 0.36,
    "event_offline": 0.34,
    "podcast": 0.30,
    "analyst": 0.28,
    "linkedin_organic": 0.26,
    "newsletter": 0.22,
    "outbound": 0.22,
    "youtube": 0.20,
    "dark_social_other": 0.19,
    "review_site": 0.18,
    "organic_search": 0.17,
    "paid_search": 0.15,
    "direct": 0.14,
    "paid_social": 0.13,
}

ACV_BASE: dict[str, int] = {
    "outbound": 46000,
    "peer_referral": 41000,
    "partner": 39000,
    "private_community": 36000,
    "event_offline": 34000,
    "analyst": 32000,
    "podcast": 28000,
    "linkedin_organic": 24000,
    "newsletter": 20000,
    "youtube": 18000,
    "dark_social_other": 17000,
    "organic_search": 16000,
    "review_site": 15000,
    "paid_social": 14000,
    "direct": 13000,
    "paid_search": 12000,
}

RESPONSE_RATE: dict[str, float] = {
    "peer_referral": 0.62,
    "private_community": 0.56,
    "podcast": 0.52,
    "event_offline": 0.48,
    "linkedin_organic": 0.46,
    "partner": 0.44,
    "newsletter": 0.42,
    "analyst": 0.42,
    "youtube": 0.40,
    "review_site": 0.38,
    "outbound": 0.36,
    "organic_search": 0.34,
    "dark_social_other": 0.33,
    "paid_search": 0.50,
    "paid_social": 0.48,
    "direct": 0.34,
}

AFTER_REMINDER_RATE = 0.20
SOURCE_BOOST: dict[str, int] = {
    "Lenny's Podcast": 5,
    "Pavilion": 4,
    "Exit Five": 3,
    "RevGenius": 2,
    "peer at Stripe": 3,
    "peer at Notion": 2,
    "Chris Walker": 2,
    "Growth Unhinged": 2,
}

PREFIXES = (
    "Marble",
    "Copper",
    "Kindred",
    "Sable",
    "Harbor",
    "Nimbus",
    "Fable",
    "Cedar",
    "Lark",
    "Moss",
    "Iris",
    "Pebble",
    "Bright",
    "Quiet",
    "Amber",
    "Silver",
    "Oak",
    "Pine",
    "Vesper",
    "Cinder",
    "Bramble",
    "Hollow",
    "Rowan",
    "Wren",
)
SUFFIXES = (
    "Labs",
    "Systems",
    "Analytics",
    "Health",
    "Logistics",
    "Studio",
    "Works",
    "Collective",
    "Group",
    "Supply",
    "Capital",
    "Holdings",
)
FIRST_NAMES = (
    "Avery",
    "Jordan",
    "Riley",
    "Quinn",
    "Skyler",
    "Rowan",
    "Emerson",
    "Hayden",
    "Parker",
    "Reese",
    "Shawn",
    "Elliot",
    "Morgan",
    "Cameron",
    "Finley",
    "Harper",
    "Sage",
    "Drew",
    "Blake",
    "Taylor",
)
LAST_NAMES = (
    "Adeyemi",
    "Cho",
    "Duarte",
    "Ellis",
    "Farooq",
    "Garcia",
    "Huang",
    "Ibarra",
    "Johal",
    "Khan",
    "Levy",
    "Moreau",
    "Novak",
    "Okoye",
    "Patel",
    "Rahman",
    "Sato",
    "Nguyen",
    "Walsh",
    "Zimmer",
)
INDUSTRIES = (
    "Software",
    "Healthcare",
    "Logistics",
    "Fintech",
    "Climate",
    "Security",
    "Devtools",
    "Retail",
    "Insurance",
    "Manufacturing",
)
TITLES = (
    "VP Marketing",
    "Director of Demand Gen",
    "CRO",
    "Head of Growth",
    "RevOps Manager",
    "CMO",
    "VP Sales",
    "Director of Marketing",
    "Founder",
    "Head of RevOps",
)
SEGMENT_MULT = {"smb": 0.72, "mid_market": 1.2, "enterprise": 2.05}


@dataclass
class PlannedLead:
    lead_id: str
    account_id: str
    created: datetime
    text: str
    channel: str
    source: str
    medium: str
    event_type: str
    respond_immediate: bool
    respond_after: bool
    response_lag_hours: int


def _choose(rng: random.Random, weights: dict[str, int]) -> str:
    labels = list(weights)
    return rng.choices(labels, weights=[weights[label] for label in labels], k=1)[0]


def _phrase_bank() -> dict[str, list[tuple[str, str, int]]]:
    bank: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    for row in load_fixtures():
        bank[row["channel_group"]].append(
            (row["text"], row["specific_source"], SOURCE_BOOST.get(row["specific_source"], 1))
        )
    return bank


def _utm(channel: str, rng: random.Random) -> tuple[str, str, str, str]:
    if channel == "direct":
        return "(direct)", "(none)", "(direct)", "(direct)"
    if channel == "organic_search":
        return "google", "organic", "(none)", "google"
    if channel == "paid_search":
        campaign = rng.choice(("brand", "forecast", "competitor"))
        return "google", "cpc", campaign, "google / cpc"
    if channel == "paid_social":
        campaign = rng.choice(("abm", "thought_leadership"))
        return "linkedin", "paid_social", campaign, "linkedin / paid"
    if channel == "outbound":
        campaign = rng.choice(("q4_sequence", "ent_sequence"))
        return "outreach", "outbound", campaign, "outreach sequence"
    if channel == "partner":
        return "partner", "referral", "si_program", "partner program"
    return "referral_program", "referral", "customer_referral", "tracked referral"


def _amount(rng: random.Random, channel: str, segment: str) -> float:
    raw = ACV_BASE[channel] * SEGMENT_MULT[segment] * rng.uniform(0.78, 1.38)
    return float(max(4000, int(round(raw / 100.0) * 100)))


def build_book(
    service: SurveyService,
    *,
    account_count: int = 220,
    seed: int = 11,
    as_of: datetime = AS_OF,
) -> dict[str, int]:
    if not isinstance(service.clock, FrozenClock):
        raise TypeError("build_book requires a FrozenClock")
    rng = random.Random(seed)
    bank = _phrase_bank()
    for weights in LATENT_GIVEN_SOFTWARE.values():
        if sum(weights.values()) != 100:
            raise RuntimeError("latent weights must sum to 100")
        for channel in weights:
            if channel not in bank:
                raise RuntimeError(f"no phrases for {channel}")

    names = [f"{prefix} {suffix}" for prefix in PREFIXES for suffix in SUFFIXES]
    rng.shuffle(names)
    if account_count > len(names):
        raise RuntimeError("account_count exceeds the fictional company name list")
    companies = names[:account_count]
    plans: list[PlannedLead] = []
    closed_responder: dict[str, list[str]] = defaultdict(list)
    closed_other: dict[str, list[str]] = defaultdict(list)
    delay = timedelta(seconds=service.settings.survey_delay_seconds)
    reminder = timedelta(seconds=service.settings.reminder_delay_seconds)

    for index, company in enumerate(companies, start=1):
        segment_roll = rng.random()
        if segment_roll < 0.20:
            segment = "enterprise"
            employees = rng.randint(2000, 14000)
        elif segment_roll < 0.50:
            segment = "mid_market"
            employees = rng.randint(200, 1999)
        else:
            segment = "smb"
            employees = rng.randint(20, 199)
        account_id = f"acct_{index:04d}"
        contact_id = f"ctc_{index:04d}"
        lead_id = f"lead_{index:04d}"
        first = FIRST_NAMES[index % len(FIRST_NAMES)]
        last = LAST_NAMES[(index * 3) % len(LAST_NAMES)]
        software = _choose(rng, SOFTWARE_WEIGHTS)
        latent = _choose(rng, LATENT_GIVEN_SOFTWARE[software])
        phrases = bank[latent]
        text, source = _weighted_phrase(rng, phrases)
        created = as_of - timedelta(days=rng.randint(1, 168), hours=rng.randint(0, 23))
        event_type = "demo_booked" if rng.random() < 0.62 else "signup"
        medium = rng.choices(("web", "email", "slack"), weights=(5, 3, 2), k=1)[0]
        respond_immediate = rng.random() < RESPONSE_RATE[latent]
        respond_after = (not respond_immediate) and (rng.random() < AFTER_REMINDER_RATE)
        send_at = created + delay
        will_answer = respond_immediate or (
            respond_after and send_at + reminder + timedelta(hours=8) <= as_of
        )
        utm_source, utm_medium, utm_campaign, detail = _utm(software, rng)
        service.store.execute(
            """
            INSERT INTO crm_accounts (account_id, name, segment, industry, employee_count, is_sandbox)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (account_id, company, segment, INDUSTRIES[index % len(INDUSTRIES)], employees),
        )
        service.store.execute(
            """
            INSERT INTO crm_contacts (contact_id, account_id, full_name, email, title, is_sandbox)
            VALUES (?, ?, ?, ?, ?, 0)
            """,
            (
                contact_id,
                account_id,
                f"{first} {last}",
                f"{first}.{last}.{index}@example.test".lower(),
                TITLES[index % len(TITLES)],
            ),
        )
        service.store.execute(
            """
            INSERT INTO crm_leads (
              lead_id, account_id, contact_id, trigger_event, created_at,
              utm_source, utm_medium, utm_campaign, last_touch_channel, last_touch_detail,
              sim_latent_channel, sim_latent_source, is_sandbox
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                lead_id,
                account_id,
                contact_id,
                event_type,
                to_iso(created),
                utm_source,
                utm_medium,
                utm_campaign,
                software,
                detail,
                latent,
                source,
            ),
        )
        if rng.random() < 0.84:
            opp_id, closed = _insert_opportunity(
                service, rng, index, account_id, lead_id, company, latent, segment, created, as_of
            )
            if closed:
                bucket = closed_responder if will_answer else closed_other
                bucket[latent].append(opp_id)
        plans.append(
            PlannedLead(
                lead_id=lead_id,
                account_id=account_id,
                created=created,
                text=text,
                channel=latent,
                source=source,
                medium=medium,
                event_type=event_type,
                respond_immediate=respond_immediate,
                respond_after=respond_after,
                response_lag_hours=rng.randint(2, 20),
            )
        )

    _apply_win_quota(service, rng, closed_responder, floor=True)
    _apply_win_quota(service, rng, closed_other, floor=False)
    plans.sort(key=lambda item: item.created)
    for plan in plans:
        service.clock.set(plan.created)
        service.ingest_event(
            lead_id=plan.lead_id,
            event_type=plan.event_type,
            medium=plan.medium,
            idempotency_key=f"seed-event-{plan.lead_id}",
        )
        send_at = plan.created + delay
        service.clock.set(send_at)
        service.dispatch_due()
        if plan.respond_immediate:
            service.clock.set(send_at + timedelta(hours=plan.response_lag_hours))
            _submit(service, plan)

    for plan in plans:
        if plan.respond_immediate:
            continue
        send_at = plan.created + delay
        remind_at = send_at + reminder
        if remind_at > as_of:
            continue
        invitation = service.store.fetchone(
            "SELECT status, reminded_at, token FROM survey_invitations WHERE lead_id = ?",
            (plan.lead_id,),
        )
        if invitation is None or invitation["status"] == "responded":
            continue
        if invitation["status"] == "sent":
            service.clock.set(remind_at)
            service.dispatch_due()
        if plan.respond_after and remind_at + timedelta(hours=8) <= as_of:
            service.clock.set(remind_at + timedelta(hours=8))
            _submit(service, plan)

    service.clock.set(as_of)
    return {
        "accounts": account_count,
        "leads": len(plans),
        "seed": seed,
    }


def _weighted_phrase(rng: random.Random, phrases: list[tuple[str, str, int]]) -> tuple[str, str]:
    index = rng.choices(range(len(phrases)), weights=[item[2] for item in phrases], k=1)[0]
    text, source, _weight = phrases[index]
    return text, source


def _apply_win_quota(
    service: SurveyService,
    rng: random.Random,
    groups: dict[str, list[str]],
    *,
    floor: bool,
) -> None:
    """Assign closed-won flags so the realized rate matches WIN_RATE.

    Independent coin flips on a small paid cohort often produce zero wins and
    make the comparison unreadable. The quota is the designed rate, applied to
    the rows that will actually be surveyed. It is not read by the marts.
    """
    for channel, opp_ids in groups.items():
        order = list(opp_ids)
        rng.shuffle(order)
        wins = int(round(len(order) * WIN_RATE[channel]))
        if floor and wins == 0 and len(order) >= 4 and WIN_RATE[channel] > 0:
            wins = 1
        for opp_id in order[:wins]:
            service.store.execute(
                """
                UPDATE crm_opportunities
                SET is_won = 1, stage = 'closed_won'
                WHERE opportunity_id = ?
                """,
                (opp_id,),
            )


def _insert_opportunity(
    service: SurveyService,
    rng: random.Random,
    index: int,
    account_id: str,
    lead_id: str,
    company: str,
    latent: str,
    segment: str,
    created: datetime,
    as_of: datetime,
) -> tuple[str, bool]:
    opened = created + timedelta(days=2)
    if opened > as_of:
        opened = created
    amount = _amount(rng, latent, segment)
    opp_id = f"opp_{index:04d}"
    if rng.random() < 0.75:
        closed_at = opened + timedelta(days=21)
        if closed_at > as_of:
            closed_at = as_of
        closed_iso: str | None = to_iso(closed_at)
        stage = "closed_lost"
        is_won = 0
        is_closed = 1
    else:
        stage = rng.choice(("discovery", "evaluation", "negotiation"))
        closed_iso = None
        is_won = 0
        is_closed = 0
    service.store.execute(
        """
        INSERT INTO crm_opportunities (
          opportunity_id, account_id, lead_id, name, stage, amount_arr,
          created_at, closed_at, is_won, is_closed, is_sandbox
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            opp_id,
            account_id,
            lead_id,
            f"{company} — Halcyon Forecast",
            stage,
            amount,
            to_iso(opened),
            closed_iso,
            is_won,
            is_closed,
        ),
    )
    return opp_id, bool(is_closed)


def _submit(service: SurveyService, plan: PlannedLead) -> None:
    invitation = service.store.fetchone(
        "SELECT token, medium, status FROM survey_invitations WHERE lead_id = ?",
        (plan.lead_id,),
    )
    if invitation is None or invitation["status"] == "responded":
        return
    via = {"web": "web_embed", "email": "email_link", "slack": "slack"}[invitation["medium"]]
    service.submit_response(
        invitation["token"],
        plan.text,
        via,
        idempotency_key=f"seed-response-{plan.lead_id}",
    )

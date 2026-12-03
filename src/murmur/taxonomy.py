"""Closed taxonomy for self-reported B2B discovery.

Dark social, in this product, means a buyer-stated source that ad platforms
usually file under Direct or Organic: podcasts, private communities, peer
referrals, organic social, offline events, newsletters, YouTube, and analysts.
"""

from __future__ import annotations

from dataclasses import dataclass

CHANNEL_GROUPS: tuple[str, ...] = (
    "podcast",
    "private_community",
    "peer_referral",
    "linkedin_organic",
    "event_offline",
    "newsletter",
    "youtube",
    "review_site",
    "analyst",
    "dark_social_other",
    "paid_search",
    "paid_social",
    "organic_search",
    "outbound",
    "partner",
    "direct",
)

DARK_SOCIAL: frozenset[str] = frozenset(
    {
        "podcast",
        "private_community",
        "peer_referral",
        "linkedin_organic",
        "event_offline",
        "newsletter",
        "youtube",
        "analyst",
        "dark_social_other",
    }
)

# Review sites are buyer-reported but usually pixel-visible, so they stay out
# of the dark-social family. Direct and organic search are the software buckets
# this product exists to challenge.
FAMILY_ORDER: tuple[str, ...] = ("dark_social", "paid", "outbound", "partner", "other")


def family_of(channel_group: str) -> str:
    if channel_group in DARK_SOCIAL:
        return "dark_social"
    if channel_group in {"paid_search", "paid_social"}:
        return "paid"
    if channel_group == "outbound":
        return "outbound"
    if channel_group == "partner":
        return "partner"
    return "other"


@dataclass(frozen=True)
class Entity:
    """A proper noun the rules classifier is allowed to name."""

    name: str
    channel: str
    kind: str
    aliases: tuple[str, ...]


# Longest alias wins when several match. Keep short aliases unambiguous:
# "acquired" alone is not a podcast, "g2" is matched on token boundaries.
ENTITIES: tuple[Entity, ...] = (
    Entity(
        "Lenny's Podcast",
        "podcast",
        "show",
        ("lenny's podcast", "lennys podcast", "lenny rachitsky podcast", "lenny podcast"),
    ),
    Entity("Exit Five", "podcast", "show", ("exit five podcast", "exit five episode")),
    Entity(
        "Acquired",
        "podcast",
        "show",
        ("acquired podcast", "on acquired", "listened to acquired", "episode of acquired"),
    ),
    Entity("My First Million", "podcast", "show", ("my first million", "mfm podcast")),
    Entity(
        "The Logan Bartlett Show",
        "podcast",
        "show",
        ("logan bartlett show", "logan bartlett podcast", "the logan bartlett show"),
    ),
    Entity("20VC", "podcast", "show", ("20vc", "20 vc", "twenty minute vc", "harry stebbings")),
    Entity("Marketing Against the Grain", "podcast", "show", ("marketing against the grain",)),
    Entity("SaaStr Podcast", "podcast", "show", ("saastr podcast",)),
    Entity("Invest Like the Best", "podcast", "show", ("invest like the best",)),
    Entity("The GTM Podcast", "podcast", "show", ("the gtm podcast", "gtm podcast")),
    Entity(
        "Pavilion",
        "private_community",
        "community",
        ("pavilion slack", "pavilion community", "in pavilion", "pavilion"),
    ),
    Entity("RevGenius", "private_community", "community", ("revgenius", "rev genius")),
    Entity(
        "Exit Five",
        "private_community",
        "community",
        ("exit five slack", "exit five community", "in exit five"),
    ),
    Entity("Superpath", "private_community", "community", ("superpath",)),
    Entity(
        "Demand Curve",
        "private_community",
        "community",
        ("demand curve community", "demand curve slack", "demand curve"),
    ),
    Entity("Refine Labs", "private_community", "community", ("refine labs",)),
    Entity("Modern Sales Pros", "private_community", "community", ("modern sales pros",)),
    Entity("Revenue Collective", "private_community", "community", ("revenue collective",)),
    Entity("Pavilion dinner", "event_offline", "event", ("pavilion dinner",)),
    Entity("SaaStr Annual", "event_offline", "event", ("saastr annual", "at saastr")),
    Entity(
        "Lenny's Newsletter",
        "newsletter",
        "newsletter",
        ("lenny's newsletter", "lennys newsletter", "lenny newsletter"),
    ),
    Entity("Growth Unhinged", "newsletter", "newsletter", ("growth unhinged",)),
    Entity("Exit Five newsletter", "newsletter", "newsletter", ("exit five newsletter",)),
    Entity("Pipeline Weekly", "newsletter", "newsletter", ("pipeline weekly",)),
    Entity("G2", "review_site", "review", ("g2 grid", "g2 crowd", "g2")),
    Entity("Capterra", "review_site", "review", ("capterra",)),
    Entity("TrustRadius", "review_site", "review", ("trustradius", "trust radius")),
    Entity("Gartner", "analyst", "analyst", ("gartner",)),
    Entity("Forrester", "analyst", "analyst", ("forrester",)),
    Entity("IDC", "analyst", "analyst", ("idc",)),
    Entity("Chris Walker", "linkedin_organic", "creator", ("chris walker",)),
    Entity("Dave Gerhardt", "linkedin_organic", "creator", ("dave gerhardt",)),
    Entity("Kyle Poyar", "linkedin_organic", "creator", ("kyle poyar",)),
    Entity("April Dunford", "linkedin_organic", "creator", ("april dunford",)),
    Entity("Amanda Natividad", "linkedin_organic", "creator", ("amanda natividad",)),
    Entity("Katelyn Bourgoin", "linkedin_organic", "creator", ("katelyn bourgoin",)),
)

BRANDS: dict[str, str] = {
    "stripe": "Stripe",
    "notion": "Notion",
    "figma": "Figma",
    "datadog": "Datadog",
    "snowflake": "Snowflake",
    "atlassian": "Atlassian",
    "hubspot": "HubSpot",
    "rippling": "Rippling",
    "accenture": "Accenture",
    "deloitte": "Deloitte",
    "salesforce": "Salesforce",
    "slack": "Slack",
    "google": "Google",
    "linkedin": "LinkedIn",
}

REJECTED_COMPANIES: frozenset[str] = frozenset(
    {
        "me",
        "you",
        "them",
        "us",
        "a",
        "the",
        "my",
        "our",
        "your",
        "someone",
        "somebody",
        "it",
        "this",
        "that",
        "friend",
        "her",
        "him",
        "his",
        "she",
        "he",
    }
)

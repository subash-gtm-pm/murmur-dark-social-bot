"""Deterministic taxonomy classifier.

Priority, highest score wins:
1. Named show, community, newsletter, event, review site, analyst, or creator.
2. A peer referral that names a company.
3. An explicit paid cue (ad, ppc, sponsored).
4. An explicit partner or outbound cue.
5. Generic peer language.
6. A generic channel word (podcast, slack, linkedin, youtube).
7. Search or direct statements.
8. Vague word of mouth.

A named dark-social entity outranks an ad in the same sentence. The survey
asks how the buyer heard about us, and the pixel already kept the ad.
Negation in the two words before a match ("not a podcast", "not an ad")
drops that match.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from murmur.pii import scrub
from murmur.taxonomy import BRANDS, CHANNEL_GROUPS, ENTITIES, REJECTED_COMPANIES, Entity

_APOSTROPHE = re.compile(r"[’']")
_DM = re.compile(r"\bdm['’]?d\b|\bdmed\b")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_SPACE = re.compile(r"\s+")
# Negation has to sit immediately in front of the cue. "not a podcast person, I googled"
# must drop "podcast" and keep "googled", so the window is three words, not the whole clause.
_NEGATION = re.compile(r"\b(?:not|never|no|dont|do not|without|isnt|wasnt)\b(?:\s+\w+){0,2}\s*$")

PEER_ROLES = (
    "friend|colleague|coworker|co worker|vp|director|cro|cmo|cto|ceo|"
    "boss|manager|buddy|teammate|someone|founder"
)
_PEER_COMPANY = re.compile(
    rf"\b(?:{PEER_ROLES})\b(?:\s+[a-z]+){{0,4}}?\s+(?:at|from)\s+([a-z0-9][a-z0-9&.+-]{{1,32}})"
)
_PARTNER_COMPANY = re.compile(
    r"\bpartner\b(?:\s+[a-z]+){0,3}?\s+(?:at|from)\s+([a-z0-9][a-z0-9&.+-]{1,32})"
)

# Explicit patterns: regex, channel, source, score.
_EXPLICIT: tuple[tuple[str, str, str, float], ...] = (
    (r"\blinkedin ads?\b", "paid_social", "LinkedIn Ads", 8.4),
    (r"\bad on linkedin\b", "paid_social", "LinkedIn Ads", 8.4),
    (r"\bsponsored linkedin\b", "paid_social", "LinkedIn Ads", 8.4),
    (r"\bpaid social on linkedin\b", "paid_social", "LinkedIn Ads", 8.6),
    (r"\bfacebook ads?\b", "paid_social", "Meta Ads", 8.4),
    (r"\bad on facebook\b", "paid_social", "Meta Ads", 8.4),
    (r"\bmeta ads?\b", "paid_social", "Meta Ads", 8.4),
    (r"\bgoogle ads?\b", "paid_search", "Google Ads", 8.4),
    (r"\badwords\b", "paid_search", "Google Ads", 8.4),
    (r"\bppc\b", "paid_search", "Google Ads", 8.4),
    (r"\bpaid search\b", "paid_search", "Google Ads", 8.2),
    (r"\bsponsored result\b", "paid_search", "Google Ads", 8.2),
    (r"\bpromoted post\b", "paid_social", "paid social", 8.0),
    (r"\bpaid social\b", "paid_social", "paid social", 8.0),
    (r"\bclicked an ad\b", "paid_search", "unspecified ad", 8.0),
    (r"\ban ad\b", "paid_search", "unspecified ad", 7.8),
    (r"\bimplementation partner\b", "partner", "partner referral", 7.6),
    (r"\bagency partner\b", "partner", "partner referral", 7.6),
    (r"\bchannel partner\b", "partner", "partner referral", 7.6),
    (r"\bpartner referral\b", "partner", "partner referral", 7.6),
    (r"\breferred by a partner\b", "partner", "partner referral", 7.6),
    (r"\bour partner\b", "partner", "partner referral", 7.6),
    (r"\bsalesforce si\b", "partner", "partner referral", 7.6),
    (r"\bcold emails?\b", "outbound", "sales outbound", 7.4),
    (r"\bcold calls?\b", "outbound", "sales outbound", 7.4),
    (r"\bcold outreach\b", "outbound", "sales outbound", 7.4),
    (r"\byour sdr\b", "outbound", "sales outbound", 7.4),
    (r"\ban sdr\b", "outbound", "sales outbound", 7.4),
    (r"\bbdr\b", "outbound", "sales outbound", 7.4),
    (r"\byour rep\b", "outbound", "sales outbound", 7.4),
    (r"\boutbound sequence\b", "outbound", "sales outbound", 7.4),
    (r"\byou emailed me\b", "outbound", "sales outbound", 7.4),
    (r"\brep reached out\b", "outbound", "sales outbound", 7.4),
    (r"\bsales rep reached\b", "outbound", "sales outbound", 7.4),
)

_GENERIC: tuple[tuple[str, str, str], ...] = (
    (r"\bpodcast\b", "podcast", "unnamed podcast"),
    (r"\bprivate slack\b", "private_community", "private community"),
    (r"\bslack community\b", "private_community", "private community"),
    (r"\bslack group\b", "private_community", "private community"),
    (r"\bcommunity slack\b", "private_community", "private community"),
    (r"\blinkedin\b", "linkedin_organic", "LinkedIn"),
    (r"\blinked in\b", "linkedin_organic", "LinkedIn"),
    (r"\byoutube\b", "youtube", "YouTube"),
    (r"\byt video\b", "youtube", "YouTube"),
    (r"\bnewsletter\b", "newsletter", "newsletter"),
    (r"\bsubstack\b", "newsletter", "newsletter"),
    (r"\bconference\b", "event_offline", "offline event"),
    (r"\bmeetup\b", "event_offline", "offline event"),
    (r"\bdinner\b", "event_offline", "offline event"),
    (r"\bhappy hour\b", "event_offline", "offline event"),
    (r"\btradeshow\b", "event_offline", "offline event"),
    (r"\btrade show\b", "event_offline", "offline event"),
    (r"\bsummit\b", "event_offline", "offline event"),
    (r"\bwebinar\b", "event_offline", "offline event"),
)

_PEER: tuple[str, ...] = (
    r"\bfriend\b",
    r"\bcolleague\b",
    r"\bcoworker\b",
    r"\bco worker\b",
    r"\bmy boss\b",
    r"\bmy cro\b",
    r"\bmy cmo\b",
    r"\btold me\b",
    r"\bintro from\b",
    r"\bintroduction from\b",
    r"\bdm\b",
    r"\btexted me\b",
    r"\bbuddy\b",
    r"\bold coworker\b",
    r"\bformer colleague\b",
    r"\bword of mouth from a friend\b",
)

_SEARCH: tuple[tuple[str, str, str], ...] = (
    (r"\bgoogled\b", "organic_search", "organic search"),
    (r"\bgoogle search\b", "organic_search", "organic search"),
    (r"\bsearched google\b", "organic_search", "organic search"),
    (r"\bsearched for\b", "organic_search", "organic search"),
    (r"\blooked you up\b", "organic_search", "organic search"),
    (r"\bfound you on google\b", "organic_search", "organic search"),
    (r"\borganic search\b", "organic_search", "organic search"),
)

_DIRECT: tuple[tuple[str, str, str], ...] = (
    (r"\btyped (?:your|the) url\b", "direct", "direct"),
    (r"\bbookmarked\b", "direct", "direct"),
    (r"\bwent direct\b", "direct", "direct"),
    (r"\bdirect traffic\b", "direct", "direct"),
    (r"\bknew the website\b", "direct", "direct"),
    (r"\bcame straight to the site\b", "direct", "direct"),
    (r"\balready knew the url\b", "direct", "direct"),
)

_VAGUE: tuple[tuple[str, str, str, float], ...] = (
    (r"\bword of mouth\b", "dark_social_other", "word of mouth", 3.2),
    (r"\bnot sure\b", "dark_social_other", "unspecified", 2.0),
    (r"\bno idea\b", "dark_social_other", "unspecified", 2.0),
    (r"\bdont remember\b", "dark_social_other", "unspecified", 2.0),
    (r"\bdo not remember\b", "dark_social_other", "unspecified", 2.0),
    (r"\bcant recall\b", "dark_social_other", "unspecified", 2.0),
    (r"\bcan not recall\b", "dark_social_other", "unspecified", 2.0),
    (r"\bforget\b", "dark_social_other", "unspecified", 2.0),
    (r"\bsomeone mentioned\b", "dark_social_other", "unspecified", 2.0),
    (r"\bsomewhere online\b", "dark_social_other", "unspecified", 2.0),
    (r"\bit was a person\b", "dark_social_other", "unspecified", 2.0),
)


def fold(text: str) -> str:
    """Make aliases match despite apostrophes, 'DM'd', and punctuation.

    Folding is for matching only. The stored quote keeps the scrubbed original.
    """
    lowered = text.lower().replace("’", "'")
    lowered = _DM.sub(" dm ", lowered)
    lowered = _APOSTROPHE.sub("", lowered)
    lowered = _NON_ALNUM.sub(" ", lowered)
    return _SPACE.sub(" ", lowered).strip()


def _negated(folded: str, start: int) -> bool:
    window = folded[max(0, start - 48) : start]
    return _NEGATION.search(window) is not None


def _company(token: str) -> str | None:
    key = token.strip(" .,-").lower()
    if len(key) < 2 or key in REJECTED_COMPANIES:
        return None
    if key in BRANDS:
        return BRANDS[key]
    return key[:1].upper() + key[1:]


@dataclass(frozen=True)
class Hit:
    channel_group: str
    specific_source: str
    score: float
    evidence: str
    start: int
    span_len: int


@dataclass(frozen=True)
class Classification:
    channel_group: str
    specific_source: str
    confidence: float
    verbatim_quote: str
    method: str
    evidence: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def _confidence(score: float) -> float:
    """Map rule score to a display rank, capped at 0.97.

    A named entity (score 12) lands near 0.97 and a vague memory near 0.58.
    The cap stays under 1 so a rule never looks like a calibrated probability.
    """
    return round(min(0.97, 0.50 + score * 0.04), 2)


def _creator_channel(entity: Entity, folded: str, start: int) -> str:
    if entity.kind != "creator":
        return entity.channel
    if re.search(r"\byoutube\b|\byt video\b", folded):
        return "youtube"
    podcast = re.search(r"\bpodcast\b", folded)
    if podcast and not _negated(folded, podcast.start()):
        return "podcast"
    if re.search(r"\bnewsletter\b", folded):
        return "newsletter"
    return "linkedin_organic"


def _entity_hits(folded: str) -> list[Hit]:
    hits: list[Hit] = []
    hay = f" {folded} "
    for entity in ENTITIES:
        for alias in entity.aliases:
            needle = fold(alias)
            if not needle:
                continue
            token = f" {needle} "
            cursor = 0
            while True:
                idx = hay.find(token, cursor)
                if idx < 0:
                    break
                if not _negated(folded, idx):
                    hits.append(
                        Hit(
                            channel_group=_creator_channel(entity, folded, idx),
                            specific_source=entity.name,
                            score=12.0,
                            evidence=f"alias:{needle}",
                            start=idx,
                            span_len=len(needle),
                        )
                    )
                    break
                cursor = idx + 1
    return hits


def _pattern_hits(folded: str, patterns: tuple, score: float | None = None) -> list[Hit]:
    hits: list[Hit] = []
    for item in patterns:
        if score is None:
            regex, channel, source, pattern_score = item
        else:
            regex, channel, source = item
            pattern_score = score
        for match in re.finditer(regex, folded):
            if _negated(folded, match.start()):
                continue
            hits.append(
                Hit(
                    channel_group=channel,
                    specific_source=source,
                    score=pattern_score,
                    evidence=f"pattern:{match.group(0)}",
                    start=match.start(),
                    span_len=len(match.group(0)),
                )
            )
            break
    return hits


def _peer_hit(folded: str) -> Hit | None:
    company = None
    start = 10_000
    for match in _PEER_COMPANY.finditer(folded):
        if _negated(folded, match.start()):
            continue
        named = _company(match.group(1))
        if named:
            company = named
            start = match.start()
            break
    peer_start = None
    evidence = "pattern:peer"
    for regex in _PEER:
        match = re.search(regex, folded)
        if match and not _negated(folded, match.start()):
            peer_start = match.start()
            evidence = f"pattern:{match.group(0)}"
            break
    if company:
        return Hit(
            channel_group="peer_referral",
            specific_source=f"peer at {company}",
            score=10.0,
            evidence=f"{evidence} company:{company}",
            start=start,
            span_len=len(company) + 8,
        )
    if peer_start is not None:
        return Hit(
            channel_group="peer_referral",
            specific_source="peer referral",
            score=6.0,
            evidence=evidence,
            start=peer_start,
            span_len=8,
        )
    return None


def _partner_hit(folded: str, base: list[Hit]) -> None:
    if not any(hit.channel_group == "partner" for hit in base):
        return
    for match in _PARTNER_COMPANY.finditer(folded):
        if _negated(folded, match.start()):
            continue
        company = _company(match.group(1))
        if not company:
            continue
        base.append(
            Hit(
                channel_group="partner",
                specific_source=f"partner at {company}",
                score=7.8,
                evidence=f"pattern:partner at {company}",
                start=match.start(),
                span_len=len(match.group(0)),
            )
        )
        return


def _choose(hits: list[Hit]) -> Hit:
    """Prefer the higher score, then the longer phrase, then the earlier one.

    Longer span is why 'Pavilion dinner' beats the shorter 'Pavilion' alias
    inside the same sentence.
    """
    return max(hits, key=lambda hit: (hit.score, hit.span_len, -hit.start))


class RulesClassifier:
    method = "rules"

    def classify(self, text: str) -> Classification:
        verbatim = scrub(text or "")
        folded = fold(verbatim)
        if len(folded) < 2:
            return Classification(
                channel_group="dark_social_other",
                specific_source="unspecified",
                confidence=0.2,
                verbatim_quote=verbatim,
                method=self.method,
                evidence="empty",
            )
        hits = _entity_hits(folded)
        hits.extend(_pattern_hits(folded, _EXPLICIT))
        hits.extend(_pattern_hits(folded, _GENERIC, 4.5))
        hits.extend(_pattern_hits(folded, _SEARCH, 4.0))
        hits.extend(_pattern_hits(folded, _DIRECT, 4.2))
        hits.extend(_pattern_hits(folded, _VAGUE))
        peer = _peer_hit(folded)
        if peer:
            hits.append(peer)
        _partner_hit(folded, hits)
        if not hits:
            hits.append(
                Hit(
                    channel_group="dark_social_other",
                    specific_source="unspecified",
                    score=1.5,
                    evidence="no pattern",
                    start=0,
                    span_len=0,
                )
            )
        for hit in hits:
            if hit.channel_group not in CHANNEL_GROUPS:
                raise RuntimeError(f"classifier emitted unknown channel {hit.channel_group}")
        best = _choose(hits)
        return Classification(
            channel_group=best.channel_group,
            specific_source=best.specific_source,
            confidence=_confidence(best.score),
            verbatim_quote=verbatim,
            method=self.method,
            evidence=best.evidence,
        )

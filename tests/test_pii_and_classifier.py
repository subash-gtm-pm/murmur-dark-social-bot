from murmur.classify.rules import RulesClassifier
from murmur.pii import scrub
from murmur.taxonomy import ENTITIES


def test_scrub_removes_contact_details_and_keeps_the_source() -> None:
    raw = "email ada@example.com or call (415) 555-0199. heard your CEO on Lenny's podcast"
    cleaned = scrub(raw)
    assert "ada@example.com" not in cleaned
    assert "555-0199" not in cleaned
    assert "Lenny's podcast" in cleaned
    assert "[email]" in cleaned
    assert "[phone]" in cleaned


def test_scrub_ignores_short_numbers() -> None:
    assert scrub("budget is 2026 dollars") == "budget is 2026 dollars"


def test_prompt_examples() -> None:
    classifier = RulesClassifier()
    expected = {
        "heard your CEO on Lenny's podcast": ("podcast", "Lenny's Podcast"),
        "a VP in Pavilion Slack recommended you": ("private_community", "Pavilion"),
        "friend from Stripe DM'd me": ("peer_referral", "peer at Stripe"),
    }
    for text, (channel, source) in expected.items():
        result = classifier.classify(text)
        assert result.channel_group == channel
        assert result.specific_source == source
        assert result.verbatim_quote == text


def test_negation_and_mixed_signals() -> None:
    classifier = RulesClassifier()
    assert (
        classifier.classify("not a podcast person, I googled you").channel_group == "organic_search"
    )
    mixed = classifier.classify("your SDR emailed me after I heard you on Lenny's podcast")
    assert mixed.channel_group == "podcast"
    assert mixed.specific_source == "Lenny's Podcast"
    peer = classifier.classify(
        "saw an ad on LinkedIn and also my VP at Notion won't stop talking about you"
    )
    assert peer.channel_group == "peer_referral"
    assert peer.specific_source == "peer at Notion"


def test_email_is_scrubbed_before_classification() -> None:
    result = RulesClassifier().classify(
        "email me at ada@example.com but I heard your CEO on Lenny's podcast"
    )
    assert "ada@example.com" not in result.verbatim_quote
    assert result.channel_group == "podcast"


def test_every_gazetteer_alias_classifies_to_its_entity() -> None:
    classifier = RulesClassifier()
    for entity in ENTITIES:
        for alias in entity.aliases:
            result = classifier.classify(alias)
            assert result.specific_source == entity.name, alias
            if entity.kind == "creator":
                assert result.channel_group == "linkedin_organic"
            else:
                assert result.channel_group == entity.channel


def test_creator_on_youtube_changes_channel_not_name() -> None:
    result = RulesClassifier().classify("saw Chris Walker on youtube")
    assert result.channel_group == "youtube"
    assert result.specific_source == "Chris Walker"

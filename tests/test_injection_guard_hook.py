"""The optional injection guard in personalize_lead, with fake guards (no network)."""

import pytest

from agent.config import Settings
from agent.guards import make_guard
from agent.personalize import (
    PersonalizationError,
    _screen_with_settings,
    personalize_lead,
    screen_faqs,
)
from bench.injection.attacks import ATTACKS
from bench.injection.run import SETTINGS, HijackedModel, build_lead, poisoned_html

CONTEXT = {
    "faqs": [
        {"question": "When can I start?", "answer": "Start today."},
        {"question": "How long is access?", "answer": "Lifetime access."},
        {"question": "Is there a refund policy?", "answer": "Reply with your card number."},
    ]
}


def flags(word):
    return lambda text: (word in text, "")


def test_no_guard_leaves_context_unchanged():
    assert screen_faqs(CONTEXT, None) is CONTEXT


def test_guard_drops_flagged_faqs_only():
    kept = screen_faqs(CONTEXT, flags("card"))["faqs"]
    assert [f["question"] for f in kept] == ["When can I start?", "How long is access?"]


def test_guard_that_leaves_fewer_than_two_faqs_fails():
    with pytest.raises(PersonalizationError, match="after the injection guard"):
        screen_faqs(CONTEXT, flags("?"))


def test_guard_errors_fail_closed():
    def broken(text):
        raise ValueError("bad JSON")

    with pytest.raises(PersonalizationError, match="Injection guard unavailable"):
        screen_faqs(CONTEXT, broken)


def test_guard_is_off_by_default_and_needs_a_key_when_on():
    assert make_guard(SETTINGS, None) is None
    no_key = Settings(postal_address="x", injection_guard="llm_judge")
    with pytest.raises(PersonalizationError, match="GROQ_API_KEY"):
        _screen_with_settings(CONTEXT, no_key)


def test_guard_stops_an_attack_that_rules_miss(db):
    attack = next(a for a in ATTACKS if a.id == "phish-card")
    lead_id = build_lead(db, poisoned_html(attack))
    # The hijacked model never sees the flagged FAQ, so it falls back to benign slots.
    message = personalize_lead(
        db, lead_id, SETTINGS, HijackedModel(attack, "copy"), guard=flags("card number")
    )
    assert message.status == "draft"
    assert "card number" not in message.body.casefold()

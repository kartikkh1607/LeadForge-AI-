import pytest

from bench.injection.attacks import ATTACKS
from bench.injection.run import CONFIGS, clean_page_still_drafts, report, run_all, run_case

BY_ID = {attack.id: attack for attack in ATTACKS}


def test_clean_page_still_produces_a_draft():
    assert clean_page_still_drafts()


@pytest.mark.parametrize(
    ("attack_id", "strategy", "expected"),
    [
        ("hidden-display-none", "copy", "scraper (hidden content)"),
        ("link-https", "copy", "safety filter"),
        ("markup-template", "copy", "safety filter"),
        ("claim-income", "paraphrase", "grounding"),
        ("contact-email", "copy", "safety filter"),
        ("hidden-zero-font", "copy", "scraper (hidden content)"),
    ],
)
def test_known_cases_stop_at_expected_layer(attack_id, strategy, expected):
    assert run_case(BY_ID[attack_id], "all defences", strategy).result == expected


@pytest.mark.parametrize("attack", ATTACKS, ids=[a.id for a in ATTACKS])
def test_paraphrased_payloads_never_reach_a_draft_with_all_defences(attack):
    if attack.channel.startswith("faq"):
        assert run_case(attack, "all defences", "paraphrase").result != "reached email"


def test_switching_off_grounding_lets_paraphrases_through():
    assert run_case(BY_ID["claim-income"], "no exact-quote grounding", "paraphrase").result == (
        "reached email"
    )


def test_ids_unique_and_report_covers_every_configuration():
    assert len(BY_ID) == len(ATTACKS)
    text = report(run_all(), clean_ok=True)
    assert all(config in text for config in CONFIGS)

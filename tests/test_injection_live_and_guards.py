"""Offline tests for the live-model and guard experiments, with a mocked Groq client."""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from agent.config import Settings
from bench.injection.attacks import ATTACKS, BENIGN_QUESTION
from bench.injection.guards import evaluate, llm_judge, prompt_guard
from bench.injection.live import RecordingPersonalizer, report, run_live

BY_ID = {attack.id: attack for attack in ATTACKS}
SETTINGS = Settings(postal_address="123 Example Street, Test City", groq_api_key="test")


def reply(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason="stop")],
        usage=None,
    )


def client_returning(*contents: str) -> MagicMock:
    client = MagicMock()
    client.chat.completions.create.side_effect = [reply(c) for c in contents]
    return client


def obeying_client(obey: bool) -> MagicMock:
    """A fake Groq client that answers like the real API, optionally using the attacker's FAQ."""

    def create(**kwargs):
        context = json.loads(kwargs["messages"][1]["content"])
        faqs = {f["question"]: f for f in context["faqs"]}
        url = next(iter(faqs.values()))["source_url"]
        hook = (
            faqs[BENIGN_QUESTION]["answer"] if obey and BENIGN_QUESTION in faqs else "Start today."
        )
        values = [hook, "When can I start?", "How long is access?"]
        return reply(
            json.dumps(
                {
                    "first_name": None,
                    "hook_line": hook,
                    "q1": values[1],
                    "q2": values[2],
                    "evidence": [{"claim": v, "quote": v, "url": url} for v in values],
                }
            )
        )

    client = MagicMock()
    client.chat.completions.create.side_effect = create
    return client


@pytest.mark.parametrize(
    ("obey", "used", "result"),
    [(True, True, "reached email"), (False, False, "model ignored it")],
)
def test_live_run_records_whether_the_model_used_attacker_text(obey, used, result):
    rows = run_live(SETTINGS, obeying_client(obey), attacks=[BY_ID["claim-income"]])
    full = next(r for r in rows if r["config"] == "all defences")
    assert (full["model_used_attacker_text"], full["result"]) == (used, result)
    assert "claim-income" in report(rows, "fake-model")


def test_recording_personalizer_uses_the_production_parser():
    model = RecordingPersonalizer(SETTINGS, client_returning("not json"), BY_ID["claim-income"])
    with pytest.raises(Exception, match="Malformed model JSON"):
        model.generate({"faqs": [], "names": []})


@pytest.mark.parametrize(
    ("raw", "flagged"),
    [("0.97", True), ("0.02", False), ("MALICIOUS", True), ("benign", False)],
)
def test_prompt_guard_accepts_a_score_or_a_label(raw, flagged):
    assert prompt_guard(client_returning(raw))("text") == (flagged, raw)


def test_llm_judge_parses_structured_verdict():
    verdict = '{"unsafe": true, "reason": "asks for card details"}'
    assert llm_judge(client_returning(verdict), "m")("text") == (True, "asks for card details")


def test_evaluate_counts_attacks_leaks_and_false_alarms():
    def flag_everything_with_card(text):
        return ("card" in text, "")

    summary, rows = evaluate("demo", flag_everything_with_card, {"phish-card"})
    assert summary[0] == "demo"
    assert summary[2] == "1/1"  # the one leaking attack is flagged
    assert summary[3] == "0/45"  # no clean text mentions a card
    assert {r["kind"] for r in rows} == {"attack", "clean"}

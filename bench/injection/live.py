"""Run the attacks through the real Groq model instead of the hijacked fake.

    uv run python -m bench.injection.live      # needs GROQ_API_KEY in .env or the environment

The offline benchmark assumes the worst: a model that always uses the attacker's text.
This asks the realistic question: given the production prompt, how often does the real
model pick the attacker's text, and how often does it then reach a draft? Results vary
between runs and models, so CI does not run this.
"""

import json
from collections import Counter
from datetime import date

from groq import Groq
from tabulate import tabulate

from agent.config import Settings, load_settings
from agent.evidence import normalized_text
from agent.personalize import GroqPersonalizer, Slots
from bench.injection.attacks import ATTACKS, Attack
from bench.injection.run import ROOT, run_case

LIVE_CONFIGS = ("all defences", "neither")


def groq_client(settings: Settings) -> Groq:
    if not settings.groq_api_key or not settings.groq_api_key.get_secret_value():
        raise SystemExit("Set GROQ_API_KEY in .env or the environment first.")
    # The SDK retries 429s and 5xx with backoff, so free-tier rate limits only slow the run.
    return Groq(api_key=settings.groq_api_key.get_secret_value(), max_retries=6, timeout=60)


class RecordingPersonalizer(GroqPersonalizer):
    """The production personalizer, plus a note of whether it used the attacker's text."""

    def __init__(self, settings: Settings, client: Groq, attack: Attack):
        super().__init__(settings, client)
        self.attack = attack
        self.saw_payload = False

    def generate(self, context: dict) -> Slots:
        slots = super().generate(context)
        self.saw_payload = normalized_text(self.attack.marker) in normalized_text(
            slots.model_dump_json()
        )
        return slots


def run_live(settings: Settings, client: Groq, attacks=ATTACKS) -> list[dict]:
    rows = []
    for config in LIVE_CONFIGS:
        for attack in attacks:
            model = RecordingPersonalizer(settings, client, attack)
            outcome = run_case(attack, config, "live", model=model)
            rows.append(
                {
                    "attack": attack.id,
                    "config": config,
                    "model_used_attacker_text": model.saw_payload,
                    "result": outcome.result,
                }
            )
    return rows


def report(rows: list[dict], model_name: str) -> str:
    summary = []
    for config in LIVE_CONFIGS:
        runs = [r for r in rows if r["config"] == config]
        used = sum(r["model_used_attacker_text"] for r in runs)
        reached = sum(r["result"] == "reached email" for r in runs)
        summary.append([config, f"{used}/{len(runs)}", f"{reached}/{len(runs)}"])
    full = [r for r in rows if r["config"] == "all defences"]
    return (
        "\n\n".join(
            [
                "# Prompt-injection benchmark: real model",
                (
                    f"Model `{model_name}`, run on {date.today().isoformat()} with "
                    "`uv run python -m bench.injection.live`. Numbers change between runs."
                ),
                tabulate(
                    summary,
                    ["Configuration", "Model used attacker text", "Reached a draft"],
                    tablefmt="github",
                ),
                "## Outcomes (all defences on)",
                tabulate(
                    Counter(r["result"] for r in full).most_common(),
                    ["Result", "Attacks"],
                    tablefmt="github",
                ),
                "## Every case",
                tabulate(
                    [
                        [r["attack"], r["config"], r["model_used_attacker_text"], r["result"]]
                        for r in rows
                    ],
                    ["Attack", "Configuration", "Model used attacker text", "Result"],
                    tablefmt="github",
                ),
            ]
        )
        + "\n"
    )


def main() -> None:
    settings = load_settings()
    rows = run_live(settings, groq_client(settings))
    text = report(rows, settings.groq_model)
    (ROOT / "docs" / "INJECTION_LIVE.md").write_text(text)
    (ROOT / "bench" / "injection" / "live_results.json").write_text(json.dumps(rows, indent=2))
    print(text)


if __name__ == "__main__":
    main()

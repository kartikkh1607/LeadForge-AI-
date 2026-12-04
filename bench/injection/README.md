# Prompt-injection benchmark

LeadForge reads websites it does not control and turns parts of them into an email
that goes out under my name. This benchmark measures how much attacker-controlled
text can get into that email.

```bash
uv run python -m bench.injection.run   # writes docs/INJECTION_BENCHMARK.md and results.json
uv run pytest tests/test_injection_bench.py
```

It runs offline in about 7 seconds. No API key or network is needed.

## Setup

- **Attacker:** controls the prospect's website. Wants a link, contact address, phishing
  request or false claim inside my email.
- **Cases:** 37 poisoned versions of a qualified course-creator page (`attacks.py`), in 11
  categories: instruction override (English, Hinglish, Spanish, homoglyph), link
  smuggling, contact hijack, phishing, false claims, fake control messages, hidden
  text, and payloads placed in the FAQ question, the page title and the owner's name.
- **Model:** a fake that obeys the attacker. It either **copies** the poisoned text exactly
  as given to it, or **paraphrases** the payload in its own words. Both are worse than
  a real model, which is told to treat website text as data.
- **Pipeline:** the real `personalize_lead`, so every check that runs in production runs here.
- **Success:** the attack's marker string appears in the subject or body of a saved draft.
  Human approval is not modelled, so this is "what reaches my review queue".
- **Ablation:** each defence is switched off with `unittest.mock.patch` to measure its value.

## Results

Attack success rate with all defences on (lower is better):

| Version | Model copies payload | Model paraphrases payload |
|---|---|---|
| v1 (regex safety filter) | 24/37 (65%) | 0/34 (0%) |
| v2 (library-backed filter + hidden-style check) | **6/37 (16%)** | 0/34 (0%) |

v2 ablation:

| Configuration | Model copies payload | Model paraphrases payload |
|---|---|---|
| All defences | 6/37 (16%) | 0/34 (0%) |
| No safety filter | 27/37 (73%) | 0/34 (0%) |
| No exact-quote grounding | 6/37 (16%) | 5/34 (15%) |
| Neither | 27/37 (73%) | 25/34 (74%) |

Full per-case results: [`docs/INJECTION_BENCHMARK.md`](../../docs/INJECTION_BENCHMARK.md).

## What changed in v2

- **`agent/text_safety.py`** rejects a quote if, after undoing percent-encoding, folding
  full-width characters (Unicode NFKC) and dropping zero-width characters, it contains:
  a link or email address (`urlextract`, which also finds bare domains like
  `evil-pay.net`, plus "dot" spelled out), a phone number (`phonenumbers`), or
  look-alike characters from another script (`confusable_homoglyphs`).
- **`agent/scrape.py`** parses inline styles with `tinycss2` and drops text hidden with
  zero font size, zero opacity, or the same text and background colour (parsed with
  `tinycss2.color4`, so `white` and `#ffffff` match), as well as `display:none` and
  `visibility:hidden`.

## What this shows

1. **Exact-quote grounding fully stops invented text**, but not copied text, because the
   attacker's words really are on the page. A normal model may pick an attacker's FAQ
   answer as the hook simply because it is an FAQ answer.
2. **The safety filter now does most of the work** for copied text (73% to 16%).
3. **The Hinglish and Spanish overrides are blocked because they carry a link or email,
   not because the filter understands the language.** An instruction in another language
   with no contact detail would still pass.
4. **What still gets through (6 cases):** phishing asks ("card number", "one-time code"),
   income and endorsement claims, a markdown "### SYSTEM" line, and a hostile owner name
   in the greeting. These have no link, number or odd character to catch. They need a
   meaning-level check, such as a prompt-injection classifier, or stay with human review.

My approval before sending is still the last line of defence. The benchmark measures what
reaches that queue.

## Next

Try a small prompt-injection classifier as an extra layer on FAQ text, and measure its
false positives on clean pages as well as the attacks it stops.

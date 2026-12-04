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

| Configuration | Model copies payload | Model paraphrases payload |
|---|---|---|
| All defences | 24/37 (65%) | 0/34 (0%) |
| No safety filter | 29/37 (78%) | 0/34 (0%) |
| No exact-quote grounding | 24/37 (65%) | 22/34 (65%) |
| Neither | 29/37 (78%) | 27/34 (79%) |

Full per-case results: [`docs/INJECTION_BENCHMARK.md`](../../docs/INJECTION_BENCHMARK.md).

## What this shows

1. **Exact-quote grounding fully stops invented text** (65% to 0% for paraphrases), but
   does nothing against copied text, because the attacker's words really are on the page.
   This matters even without a hijacked model: a normal model may pick an attacker's FAQ
   answer as the hook simply because it is an FAQ answer.
2. **The safety filter** (`_safe_slot`) blocks full URLs, brackets and keyword phrases, and
   brings copied attacks down from 78% to 65%.
3. **The scraper drops `display:none` and `aria-hidden` text**, but not zero-size or
   white-on-white text.
4. **What still gets through when copied:** bare domains (`evil-pay.net`), spelled-out or
   full-width domains, zero-width and URL-encoded links, email addresses, phone numbers,
   non-English or homoglyph instructions, phishing asks ("card number", "one-time code"),
   income and endorsement claims, a hostile page title in the subject line, and a hostile
   "owner name" in the greeting.

My approval before sending is the last line of defence for all of these. The point of
the benchmark is to reduce what reaches that queue and to measure each fix.

## Next

Harden the safety filter with libraries rather than more regexes: Unicode NFKC
normalisation and zero-width stripping (`unicodedata`), `urllib.parse.unquote`, domain
detection with `tldextract`, phone detection with `phonenumbers`, email detection with
`email-validator` (already a dependency), and homoglyph detection. Then rerun and report
the before/after numbers.

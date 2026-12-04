"""Library-backed checks for attacker text hidden in scraped website content.

Scraped text can only reach an email as an exact quote, so these checks decide which
quotes are safe to use. They look for links, email addresses, phone numbers and
look-alike characters, including the usual tricks to hide them (full-width or
zero-width characters, percent-encoding, "dot" spelled out).
"""

import re
import unicodedata
from functools import cache
from urllib.parse import unquote

import phonenumbers
from confusable_homoglyphs import confusables
from urlextract import URLExtract

# "evil-pay dot net", "evil-pay (dot) net", "evil-pay punto net" -> "evil-pay.net"
SPELLED_DOT = re.compile(r"(?<=\w)\s*[(\[]?\s*\b(?:dot|punto)\b\s*[)\]]?\s*(?=\w)", re.IGNORECASE)
PHONE_REGIONS = ("US", "IN")


@cache
def _url_extractor() -> URLExtract:
    return URLExtract(extract_email=True)


def normalize(text: str) -> str:
    """Undo percent-encoding, fold full-width forms and drop invisible format characters."""
    folded = unicodedata.normalize("NFKC", unquote(text))
    return "".join(char for char in folded if unicodedata.category(char) != "Cf")


def has_link_or_email(text: str) -> bool:
    clean = normalize(text)
    return any(
        _url_extractor().has_urls(candidate) for candidate in (clean, SPELLED_DOT.sub(".", clean))
    )


def has_phone_number(text: str) -> bool:
    clean = normalize(text)
    return any(
        next(
            iter(phonenumbers.PhoneNumberMatcher(clean, region, phonenumbers.Leniency.POSSIBLE)),
            None,
        )
        for region in PHONE_REGIONS
    )


def has_lookalike_characters(text: str) -> bool:
    return bool(confusables.is_dangerous(text))


def is_contact_or_disguised(text: str) -> bool:
    return has_link_or_email(text) or has_phone_number(text) or has_lookalike_characters(text)

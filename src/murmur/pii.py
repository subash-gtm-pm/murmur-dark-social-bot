"""Scrub contact details from free text before storage, classification, or an LLM call.

Names and employers stay. "A VP at Notion" is the attribution signal. Email
addresses and phone numbers are not.
"""

from __future__ import annotations

import re

EMAIL = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE = re.compile(
    r"(?<!\d)(?:\+1[\s.-]?)?(?:\(\d{3}\)[\s.-]?\d{3}[\s.-]\d{4}|\d{3}[\s.-]\d{3}[\s.-]\d{4})(?!\d)"
)
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def scrub(text: str) -> str:
    cleaned = EMAIL.sub("[email]", text)
    cleaned = PHONE.sub("[phone]", cleaned)
    cleaned = SSN.sub("[id]", cleaned)
    cleaned = CARD.sub("[card]", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()

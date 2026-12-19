"""Deterministic scope gate and missing-input check."""
import re

from app.catalog import ENGINEERING_KEYWORDS, OUT_OF_SCOPE_KEYWORDS, SERVICES
from app.intake import assess
from app.models import InquiryIn


def _has(text: str, keywords: list[str]) -> bool:
    """Whole-word match for short keywords, word-prefix match otherwise."""
    text = text.lower()
    return any(
        re.search(rf"\b{re.escape(k)}" + (r"\b" if len(k) <= 3 else ""), text)
        for k in keywords
    )


_KEYWORDS = list(dict.fromkeys(ENGINEERING_KEYWORDS + [k for s in SERVICES.values() for k in s["keywords"]]))


def is_in_scope(inq: InquiryIn) -> bool:
    if inq.services:
        return True
    return _has(inq.description, _KEYWORDS) and not _has(inq.description, OUT_OF_SCOPE_KEYWORDS)


def missing_inputs(inq: InquiryIn) -> list[str]:
    return assess(inq).missing

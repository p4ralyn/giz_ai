"""Deterministic scope gate and missing-input check."""
import re

from app.catalog import (DESCRIPTION_MIN_DETAIL, ENGINEERING_KEYWORDS, INPUTS,
                         OUT_OF_SCOPE_KEYWORDS, PRESSURE_STANDARDS, SERVICES)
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
    needed = {i for s in inq.services for i in SERVICES[s]["required"]}
    out = [i for i in INPUTS if i in needed and i not in inq.inputs]
    if "PRESSURE_VESSEL" in inq.services and not PRESSURE_STANDARDS & set(inq.standards):
        out.append("pressure_standard")
    if len(inq.description.strip()) < DESCRIPTION_MIN_DETAIL:
        out.append("project_description")
    return out

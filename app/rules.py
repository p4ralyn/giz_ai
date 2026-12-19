"""Deterministic scope gate and service inference."""
import re

from app.catalog import ENGINEERING_KEYWORDS, OUT_OF_SCOPE_KEYWORDS, SERVICES
from app.models import InquiryIn
from app.retrieval import retrieve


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


def keyword_services(text: str) -> list[str]:
    return [c for c, s in SERVICES.items() if _has(text, s["keywords"])]


def infer_services(inq, quotes: list[dict]) -> list[str]:
    """Keyword hits, else the top retrieved quote's services, else []. inq: InquiryIn or IntakeDraft."""
    if hits := keyword_services(inq.description):
        return hits
    top = retrieve(inq, quotes, k=1) if quotes else []
    return list(top[0]["services"]) if top else []

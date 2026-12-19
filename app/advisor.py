"""Anonymised customer advisor: generic 'also consider' suggestions from past quotes."""
import hashlib
import re

from app.catalog import label
from app.retrieval import retrieve

_GENERIC = ("review", "report", "meeting", "kick-off", "admin")
_UNSAFE = [re.compile(p, re.I) for p in (
    r"\d\s*(?:[€$£]|eur\b|euro)", r"(?:[€$£]|eur\b|euro)\s*\d", r"HQ-\d",
    r"[\w.+-]+@[\w-]+\.\w+", r"\+?\d[\d\s/().-]{6,}\d", r"\d\s*(?:h|hrs?|hours?)\b",
)]


def safe(text: str, sectors: tuple = ()) -> bool:
    low = text.lower()
    return not (any(r.search(text) for r in _UNSAFE) or any(s.lower() in low for s in sectors if s))


def suggest(draft, quotes: list[dict]) -> list[dict]:
    top = retrieve(draft, quotes) if quotes else []
    services = list(draft.services) or sorted({s for q in top[:1] for s in q["services"]})
    implied = " ".join(draft.extra_scope).lower()
    sectors = tuple(q.get("client_sector", "") for q in quotes)
    texts: list[str] = []
    for s in services:
        name = label(s).lower()
        for q in top:
            for li in q["line_items"]:
                t = li["task"].lower()
                if (li["service"] == s and li["role"] != "documentation"
                        and not any(g in t for g in _GENERIC) and t not in implied):
                    texts.append(f"Similar {name} projects also included: {t}")
    for q in top:
        texts += [f"Past similar projects noted: {x}" for x in q.get("lessons", [])]
    out, seen = [], set()
    for t in texts:
        if t not in seen and safe(t, sectors):
            seen.add(t)
            out.append({"id": hashlib.sha1(t.encode()).hexdigest()[:8], "text": t})
    return out[:6]

"""Anonymised customer advisor: generic 'also consider' suggestions from past quotes."""
import hashlib
import re
from itertools import zip_longest

from app.catalog import label
from app.retrieval import retrieve
from app.rules import infer_services, is_in_scope
from app.validator import _URL

_GENERIC = ("review", "report", "meeting", "kick-off", "admin")
_CUR = r"(?:[€$£]|eur(?:os?)?\b|usd\b|chf\b|gbp\b|dollars?\b)"
_NUM = r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|forty|fifty|hundred)"
_UNSAFE = [_URL] + [re.compile(p, re.I) for p in (
    rf"\d\s*{_CUR}", rf"{_CUR}\s*\d", rf"\b{_NUM}\s+{_CUR}", r"\d+\s*k\b", r"HQ-\d",
    r"[\w.+-]+@[\w-]+\.\w+", r"\+?\d[\d\s/().-]{6,}\d", rf"(?:\d|\b{_NUM})[\s-]*(?:h|hrs?|hours?)\b",
)]


def safe(text: str, sectors: tuple = ()) -> bool:
    low = text.lower()
    return not (any(r.search(text) for r in _UNSAFE) or any(s.lower() in low for s in sectors if s))


def suggest(draft, quotes: list[dict]) -> list[dict]:
    if not draft.services and not is_in_scope(draft):
        return []
    top = retrieve(draft, quotes) if quotes else []
    services = list(draft.services) or infer_services(draft, quotes)
    implied = " ".join(draft.extra_scope).lower()
    sectors = tuple(q.get("client_sector", "") for q in quotes)
    seen: set[str] = set()

    def ok(t: str) -> bool:
        if t in seen or not safe(t, sectors):
            return False
        seen.add(t)
        return True

    per: list[list[str]] = []  # per service, <=2 tasks
    for s in services:
        tasks: list[str] = []
        for q in top:
            for li in q["line_items"]:
                t = li["task"].strip()
                if (li["service"] == s and li["role"] != "documentation" and t.lower() not in implied
                        and not any(g in t.lower() for g in _GENERIC)):
                    text = f"Similar {label(s)} projects also included: {t[:1].upper()}{t[1:]}"
                    if text not in tasks and ok(text):
                        tasks.append(text)
        per.append(tasks[:2])
    texts = [t for row in zip_longest(*per) for t in row if t]
    for q in top:
        texts += [x for x in (f"Past similar projects noted: {l}" for l in q.get("lessons", [])) if ok(x)]
    return [{"id": hashlib.sha1(t.encode()).hexdigest()[:8], "text": t} for t in texts[:6]]

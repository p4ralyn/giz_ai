"""Deterministic guardrail: checks an AI-drafted quote against rules 1-9 (spec 5.5)."""
import re

from pydantic import ValidationError

from app.catalog import RATES, SURCHARGE, label
from app.models import AgentDraft, InquiryIn

TOL = 0.01
_PRICE = re.compile(r"€|\bEUR\b|\$|\beuro?s?\b|\bHQ-\d", re.I)
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_PHONE = re.compile(r"\+?\d[\d\s/-]{7,}\d")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _has_phone(text: str) -> bool:
    return any(
        sum(c.isdigit() for c in m.group()) >= 9 and not _ISO_DATE.fullmatch(m.group().strip())
        for m in _PHONE.finditer(text)
    )


def _band(service: str, retrieved: list[dict]) -> tuple[float, float] | None:
    sums = [
        sum(li["hours"] for li in q["line_items"] if li["service"] == service)
        for q in retrieved
        if any(li["service"] == service for li in q["line_items"])
    ]
    return (min(sums), max(sums)) if sums else None


def validate(draft: dict, inq: InquiryIn, retrieved: list[dict], missing: list[str]) -> list[str]:
    try:
        d = AgentDraft.model_validate(draft)
    except ValidationError as e:
        err = e.errors()[0]
        return [f"schema: {'.'.join(map(str, err['loc']))} {err['msg']}"]

    v: list[str] = []
    q = d.quote
    ids = {r["id"] for r in retrieved}

    # rules 2, 4, 6 (per line)
    for i, li in enumerate(q.line_items, 1):
        if li.rate != RATES[li.role]:
            v.append(f"rate: line {i} role {li.role} rate {li.rate:g} != {RATES[li.role]}")
        if abs(li.amount - li.hours * li.rate) > TOL:
            v.append(f"arithmetic: line {i} amount {li.amount:g} != hours {li.hours:g} x rate {li.rate:g}")
        if not li.source_quote_ids:
            v.append(f"grounding: line {i} cites no source quote")
        for sid in li.source_quote_ids:
            if sid not in ids:
                v.append(f"grounding: line {i} cites {sid} not in retrieved set")
        if not 0.5 <= li.hours <= 80:
            v.append(f"hours: line {i} hours {li.hours:g} outside 0.5-80")

    # rule 3 totals
    sub = sum(li.amount for li in q.line_items)
    if abs(q.subtotal - sub) > TOL:
        v.append(f"arithmetic: subtotal {q.subtotal:g} != sum of amounts {sub:g}")
    sur = SURCHARGE[inq.urgency]
    if abs(q.urgency_surcharge_pct - sur) > 1e-9:
        v.append(f"surcharge: {q.urgency_surcharge_pct:g} != {sur:g} for urgency {inq.urgency}")
    exp_total = q.subtotal * (1 + q.urgency_surcharge_pct)
    if abs(q.total - exp_total) > TOL:
        v.append(f"arithmetic: total {q.total:g} != subtotal x (1+surcharge) {exp_total:g}")
    if q.currency != "EUR":
        v.append(f"currency: {q.currency} != EUR")

    # rule 5 coverage
    used = {li.service for li in q.line_items}
    for s in inq.services:
        if s not in used:
            v.append(f"coverage: requested service {s} has no line item")
    for s in sorted(used - set(inq.services)):
        v.append(f"coverage: line item for unrequested service {s}")

    # rule 6 total-hours band
    bands = [b for s in inq.services if (b := _band(s, retrieved))]
    if bands:
        lo, hi = 0.7 * sum(b[0] for b in bands), 1.3 * sum(b[1] for b in bands)
        hours = sum(li.hours for li in q.line_items)
        if not lo <= hours <= hi:
            v.append(f"hours: total {hours:g} outside plausible band {lo:g}-{hi:g}")

    # rule 7 checklist
    if not any("review" in c.step.lower() or (inq.language == "de" and "prüf" in c.step.lower()) for c in d.checklist):
        v.append("checklist: no engineer review step")

    # rule 8 customer feedback
    fb = d.customer_feedback
    if not fb.strip():
        v.append("feedback: empty")
    if m := _PRICE.search(fb):
        v.append(f"feedback: contains price or quote id '{m.group()}'")
    for code in missing:
        if label(code, inq.language).lower() not in fb.lower():
            v.append(f"feedback: missing input not mentioned: '{label(code, inq.language)}' ({code})")

    # rule 9 PII
    if _EMAIL.search(d.internal_summary) or _has_phone(d.internal_summary):
        v.append("pii: internal summary contains email or phone number")
    return v

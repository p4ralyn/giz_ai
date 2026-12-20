import copy
from dataclasses import replace

import pytest

from app.catalog import label
from app.intake import assess
from app.models import DraftContext
from app.validator import validate

R = [
    {"id": "HQ-2025-001", "services": ["FEA_STATIC"], "standards": [], "title": "Bracket", "description": "d",
     "line_items": [
         {"task": "Model prep", "service": "FEA_STATIC", "role": "engineer", "hours": 10, "rate": 95},
         {"task": "Review", "service": "FEA_STATIC", "role": "senior_engineer", "hours": 6, "rate": 120},
         {"task": "Report", "service": "FEA_STATIC", "role": "documentation", "hours": 4, "rate": 75}],
     "urgency": "standard", "total_eur": 1970.0, "duration_weeks": 2, "outcome": "won", "client_sector": "machinery"},
    {"id": "HQ-2025-002", "services": ["FEA_STATIC"], "standards": [], "title": "Frame", "description": "d",
     "line_items": [{"task": "FEA", "service": "FEA_STATIC", "role": "engineer", "hours": 30, "rate": 95}],
     "urgency": "standard", "total_eur": 2850.0, "duration_weeks": 3, "outcome": "won", "client_sector": "energy"},
    {"id": "HQ-2025-003", "services": ["MODAL"], "standards": [], "title": "Modal", "description": "d",
     "line_items": [{"task": "Modal", "service": "MODAL", "role": "engineer", "hours": 12, "rate": 95}],
     "urgency": "standard", "total_eur": 1140.0, "duration_weeks": 1, "outcome": "won", "client_sector": "auto"},
]


def _line(task, service, role, hours, ids):
    rate = {"senior_engineer": 120, "engineer": 95, "documentation": 75}[role]
    return dict(task=task, service=service, role=role, hours=hours, rate=rate, amount=hours * rate, source_quote_ids=ids)


@pytest.fixture
def good(make_inquiry):
    inq = make_inquiry()
    items = [_line("Model prep", "FEA_STATIC", "engineer", 10, ["HQ-2025-001"]),
             _line("Analysis", "FEA_STATIC", "senior_engineer", 6, ["HQ-2025-001"]),
             _line("Report", "FEA_STATIC", "documentation", 4, ["HQ-2025-001"])]
    sub = sum(i["amount"] for i in items)
    draft = dict(
        internal_summary="Static check of bracket, similar to a past job.",
        customer_feedback="Thank you, we received your inquiry and will get back to you.",
        quote=dict(line_items=items, subtotal=sub, urgency_surcharge_pct=0.0, total=sub, currency="EUR",
                   assumptions=[], exclusions=[]),
        checklist=[dict(step="Engineer review of draft", role="senior_engineer")],
    )
    return inq, draft


def check(good, mutate=None, retrieved=R, missing=(), inq=None):
    i, d = good
    d = copy.deepcopy(d)
    if mutate:
        mutate(d)
    inq = inq or i
    return validate(d, DraftContext(inq, retrieved, replace(assess(inq), missing=list(missing))))


def test_good_draft_passes_and_schema_error_reported(good):
    assert check(good) == []
    out = check(good, lambda d: d.pop("quote"))
    assert len(out) == 1 and out[0].startswith("schema:")


def test_pricing_rules_flagged(good):
    cases = [
        ("rate:", lambda d: d["quote"]["line_items"][0].update(rate=90, amount=900)),
        ("arithmetic:", lambda d: d["quote"].update(total=1.0)),
        ("surcharge:", lambda d: d["quote"].update(urgency_surcharge_pct=0.2)),
    ]
    for prefix, m in cases:
        assert any(x.startswith(prefix) for x in check(good, m)), prefix


def test_grounding_and_coverage_flagged(good, make_inquiry):
    out = check(good, lambda d: d["quote"]["line_items"][0].update(source_quote_ids=[]))
    assert any(x.startswith("grounding:") for x in out), "uncited"
    out = check(good, lambda d: d["quote"]["line_items"][0].update(source_quote_ids=["HQ-2025-999"]))
    assert any("HQ-2025-999" in x for x in out), "outside retrieved"
    inq = make_inquiry(services=["FEA_STATIC", "MODAL"])
    out = check(good, inq=inq)
    assert any(x.startswith("coverage:") and "MODAL" in x for x in out), "coverage"


def test_hours_out_of_band_flagged(good):
    def m(d):
        d["quote"]["line_items"][0].update(hours=70, amount=70 * 95)
        d["quote"]["subtotal"] = d["quote"]["total"] = sum(i["amount"] for i in d["quote"]["line_items"])
    out = check(good, m)
    assert any(x.startswith("hours: total") for x in out)


def test_checklist_without_review_flagged(good):
    out = check(good, lambda d: d.update(checklist=[dict(step="Send email", role="engineer")]))
    assert any(x.startswith("checklist:") for x in out)


def test_feedback_leaks_and_empty_flagged(good):
    for case, text in [("price", "Estimated cost is 2000 EUR."), ("quote id", "Similar to HQ-2025-001.")]:
        out = check(good, lambda d: d.update(customer_feedback=text))
        assert any(x.startswith("feedback:") for x in out), case
    assert "feedback: empty" in check(good, lambda d: d.update(customer_feedback="  "))


def test_feedback_must_list_missing_labels(good):
    assert any("load_spectrum" in x for x in check(good, missing=["load_spectrum"]))
    ok = lambda d: d.update(customer_feedback="Please send: " + label("load_spectrum").lower())
    assert check(good, ok, missing=["load_spectrum"]) == []
    out = check(good, missing=["load_spectrum"])
    assert any(f"'{label('load_spectrum')}' (load_spectrum)" in x for x in out), "label named"


def test_links_in_feedback_flagged_but_customer_name_not(good, make_inquiry):
    out = check(good, lambda d: d.update(customer_feedback="Thanks, visit www.example.com for more."))
    assert any("contains a link" in v for v in out)
    from app import db
    from app.llm.mock import MockClient
    from app.retrieval import retrieve
    c = db.connect(":memory:")
    db.init_db(c)
    quotes = db.load_quotes(c)
    inq = make_inquiry(name="Anna from acme.de")
    ctx = DraftContext(inq, retrieve(inq, quotes), assess(inq))
    assert not any("link" in v for v in validate(MockClient().generate_draft(ctx), ctx))
    d = MockClient().generate_draft(ctx)
    d["customer_feedback"] += " See www.evil.com."
    assert any("contains a link 'www." in v for v in validate(d, ctx))


def test_pii_in_summary_flagged_but_dates_ok(good):
    for case, text in [("email+phone", "Contact max@example.com or +49 170 1234567"), ("phone", "Call +49 30 1234567")]:
        out = check(good, lambda d: d.update(internal_summary=text))
        assert any(x.startswith("pii:") for x in out), case
    assert check(good, lambda d: d.update(internal_summary="Static check, deadline 2026-01-15, ref 10-20-30-40.")) == []

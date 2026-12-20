import re

import pytest

from app import db
from app.advisor import safe, suggest
from app.catalog import label
from app.models import IntakeDraft
from app.retrieval import retrieve


@pytest.fixture
def quotes():
    c = db.connect(":memory:")
    db.init_db(c)
    return db.load_quotes(c)


def test_suggestions_relevant_and_anonymised(quotes):
    for svc in ["FEA_STATIC", "FATIGUE", "STEEL_EC3", "PRESSURE_VESSEL", "MODAL", "THERMAL"]:
        d = IntakeDraft(services=[svc], description="welded bracket strength")
        sug = suggest(d, quotes)
        assert 0 < len(sug) <= 6 and suggest(d, quotes) == sug, svc
        sectors = {q["client_sector"].lower() for q in quotes}
        for s in sug:
            t = s["text"]
            assert len(s["id"]) == 8 and safe(t), f"{svc}: {t!r}"
            assert not re.search(r"HQ-|@|€", t) and not any(x in t.lower() for x in sectors), f"{svc}: {t!r}"
        assert any(label(svc) in s["text"] for s in sug), svc


def test_suggest_selection_rules(quotes):
    sug = suggest(IntakeDraft(services=["FEA_STATIC", "FATIGUE", "THERMAL"]), quotes)
    for svc in ("FEA_STATIC", "FATIGUE", "THERMAL"):
        assert any(label(svc) in s["text"] for s in sug), f"round robin {svc}"
    first = suggest(IntakeDraft(services=["FEA_STATIC"]), quotes)[0]["text"].split(": ", 1)[1]
    again = suggest(IntakeDraft(services=["FEA_STATIC"], extra_scope=[first]), quotes)
    assert all(not a["text"].endswith(first) for a in again if a["text"].startswith("Similar")), "extra scope"
    assert isinstance(suggest(IntakeDraft(description="static strength of a bracket"), quotes), list)
    assert suggest(IntakeDraft(), quotes) == [], "no services"
    assert suggest(IntakeDraft(description="Please design a marketing website for our bakery shop"), quotes) == [], "out of scope"


def test_safe_screen():
    for bad in [
        "costs 500 EUR", "€ 900", "about 40 h of work", "12 hours", "see HQ-2025-001", "mail a@b.com",
        "call +49 170 1234567", "5 euro", "20 euros", "50 usd", "$40", "10 CHF", "£5", "3k", "five dollars", "three hours",
    ]:
        assert not safe(bad), bad
    assert not safe("Common in machinery OEM work", ("machinery OEM",))
    assert safe("Weld details need a finer mesh")
    assert not safe("Visit https://x.io", [])


def test_boost_reorders():
    def q(i, title, std):
        return {"id": f"Q{i}", "title": title, "description": "analysis", "services": ["FEA_STATIC"], "standards": std}
    quotes = [q(1, "alpha", []), q(2, "beta", []), q(3, "gamma s355 plate", ["EN13445"])]
    assert retrieve(IntakeDraft(services=["FEA_STATIC"], description="analysis"), quotes, k=3)[0]["id"] == "Q1"
    d = IntakeDraft(services=["FEA_STATIC"], description="analysis", material_grade="S355")
    assert retrieve(d, quotes, k=3)[0]["id"] == "Q3"
    d = IntakeDraft(services=["FEA_STATIC"], description="analysis", standards=["EN13445"])
    assert retrieve(d, quotes, k=3)[0]["id"] == "Q3"


def test_route(api):
    r = api.post("/api/advisor", json={"services": ["FEA_STATIC"]})
    assert r.status_code == 200 and r.json()["suggestions"]

import re

import pytest

from app import db
from app.advisor import safe, suggest
from app.models import IntakeDraft
from app.retrieval import retrieve


@pytest.fixture
def quotes():
    c = db.connect(":memory:")
    db.init_db(c)
    return db.load_quotes(c)


def test_suggestions_relevant_and_anonymised(quotes):
    sug = suggest(IntakeDraft(services=["FEA_STATIC"], description="welded bracket strength"), quotes)
    assert 0 < len(sug) <= 6
    assert suggest(IntakeDraft(services=["FEA_STATIC"], description="welded bracket strength"), quotes) == sug
    sectors = {q["client_sector"].lower() for q in quotes}
    for s in sug:
        t = s["text"]
        assert len(s["id"]) == 8 and safe(t)
        assert not re.search(r"HQ-|@|€|eur|\d", t, re.I) and not any(x in t.lower() for x in sectors)
    assert any("static strength fea" in s["text"].lower() for s in sug)


def test_extra_scope_excluded_and_no_services_ok(quotes):
    first = suggest(IntakeDraft(services=["FEA_STATIC"]), quotes)[0]["text"].split(": ", 1)[1]
    again = suggest(IntakeDraft(services=["FEA_STATIC"], extra_scope=[first]), quotes)
    assert all(not a["text"].endswith(first) for a in again if a["text"].startswith("Similar"))
    assert isinstance(suggest(IntakeDraft(description="static strength of a bracket"), quotes), list)


@pytest.mark.parametrize("bad", [
    "costs 500 EUR", "€ 900", "about 40 h of work", "12 hours", "see HQ-2025-001", "mail a@b.com",
    "call +49 170 1234567", "5 euro",
])
def test_safe_rejects(bad):
    assert not safe(bad)


def test_safe_rejects_sector():
    assert not safe("Common in machinery OEM work", ("machinery OEM",))
    assert safe("Weld details need a finer mesh")


def test_boost_reorders(quotes):
    d = IntakeDraft(services=[], description="analysis")
    base = [q["id"] for q in retrieve(d, quotes, k=15)]
    # quote ranked last gets boosted to the top by a matching standard/grade token
    q = next(x for x in quotes if x["id"] == base[-1])
    word = re.findall(r"[a-z]{6,}", q["title"].lower())[0]
    d2 = IntakeDraft(services=[], description="analysis", material_grade=word)
    assert [x["id"] for x in retrieve(d2, quotes, k=15)].index(q["id"]) < len(base) - 1


def test_route(api):
    r = api.post("/api/advisor", json={"services": ["FEA_STATIC"]})
    assert r.status_code == 200 and r.json()["suggestions"]

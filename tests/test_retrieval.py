import pytest

from app import db
from app.catalog import RATES, SERVICES, SURCHARGE
from app.retrieval import retrieve


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    return c


@pytest.fixture
def quotes(conn):
    return db.load_quotes(conn)


def test_seed_has_exactly_15_quotes(quotes):
    assert len(quotes) == 15
    assert sorted(q["id"] for q in quotes) == [f"HQ-2025-{i:03d}" for i in range(1, 16)]
    assert sum(len(q["services"]) > 1 for q in quotes) >= 3


def test_seed_totals_consistent(quotes):
    for q in quotes:
        for li in q["line_items"]:
            assert li["role"] in RATES and li["rate"] == RATES[li["role"]]
            assert li["service"] in q["services"]
        exp = sum(li["hours"] * li["rate"] for li in q["line_items"]) * (1 + SURCHARGE[q["urgency"]])
        assert q["total_eur"] == pytest.approx(round(exp, 2))


def test_every_service_in_at_least_two_quotes(quotes):
    for s in SERVICES:
        assert sum(s in q["services"] for q in quotes) >= 2, s


def test_init_db_idempotent(conn):
    db.init_db(conn)
    assert len(db.load_quotes(conn)) == 15


def test_retrieval_prefers_same_service(quotes, make_inquiry):
    inq = make_inquiry(services=["PRESSURE_VESSEL"], standards=["EN13445"], description="Wall thickness of an air receiver")
    assert "PRESSURE_VESSEL" in retrieve(inq, quotes)[0]["services"]


def test_retrieval_covers_each_requested_service(quotes, make_inquiry):
    res = retrieve(make_inquiry(services=["FEA_STATIC", "THERMAL"]), quotes)
    assert any("FEA_STATIC" in q["services"] for q in res)
    assert any("THERMAL" in q["services"] for q in res)


def test_retrieval_no_services_returns_k(quotes, make_inquiry):
    res = retrieve(make_inquiry(services=[]), quotes, k=3)
    assert len(res) == 3
    assert len({q["id"] for q in res}) == 3


def test_inquiry_round_trip(conn):
    i1 = db.save_inquiry(conn, {"a": 1}, "ready_for_review", {"r": [1]}, "mock", True)
    i2 = db.save_inquiry(conn, {"a": 2}, "needs_info", {"r": []}, "gemini", False)
    row = db.get_inquiry(conn, i1)
    assert row["payload"] == {"a": 1} and row["result"] == {"r": [1]}
    assert row["status"] == "ready_for_review" and row["fallback_used"] is True
    assert db.get_inquiry(conn, 999) is None
    rows = db.list_inquiries(conn)
    assert [r["id"] for r in rows] == [i2, i1]
    assert rows[0]["fallback_used"] is False

import base64
import copy
import json
from pathlib import Path

from app import ingest, risk
from app.db import add_quotes, connect, init_db, load_quotes

S = Path(__file__).parent.parent / "data" / "samples"
H = {"X-Admin-Token": "demo-admin"}


def seed0():
    return copy.deepcopy(json.loads((Path(__file__).parent.parent / "data" / "historical_quotes.json").read_text())[0])


def test_samples_parse_clean():
    q, e = ingest.from_json((S / "quotes_export.json").read_text())
    assert (len(q), e) == (2, [])
    q, e = ingest.from_csv((S / "quotes_export.csv").read_text())
    assert (len(q), e) == (3, [])
    assert q[1].services == ["PRESSURE_VESSEL"] and q[1].line_items[0].actual_hours == 11 and len(q[1].lessons) == 2


def test_json_validation_errors_collected():
    good, bad_rate, bad_total, bad_id = seed0(), seed0(), seed0(), seed0()
    good["id"] = "HQ-2024-901"
    bad_rate["id"] = "HQ-2024-902"
    bad_rate["line_items"][0]["rate"] = 1
    bad_total["id"] = "HQ-2024-903"
    bad_total["total_eur"] += 5
    bad_id["id"] = "bogus"
    q, e = ingest.from_json(json.dumps([good, bad_rate, bad_total, bad_id]))
    assert [x.id for x in q] == ["HQ-2024-901"]
    assert {x["id"] for x in e} == {"HQ-2024-902", "HQ-2024-903", "bogus"}
    assert ingest.from_json("{nope")[1][0]["error"].startswith("invalid JSON")


def test_json_line_service_must_be_in_quote_services():
    d = seed0()
    d["id"] = "HQ-2024-904"
    d["line_items"][0]["service"] = "MODAL"
    assert "not in quote services" in ingest.from_json(json.dumps([d]))[1][0]["error"]


def test_csv_bad_row_reported_others_imported():
    text = (S / "quotes_export.csv").read_text().replace(",engineer,9,9,", ",wizard,9,9,")
    q, e = ingest.from_csv(text)
    assert len(q) == 2 and e[0]["id"] == "HQ-2024-103"


class Stub:
    def __init__(self, out):
        self.out, self.calls = out, []

    def extract_json(self, prompt, schema, file_bytes=None, mime=None):
        self.calls.append((file_bytes, mime))
        return self.out


def test_pdf_stub_mock_and_magic():
    pdf = (S / "legacy_quote.pdf").read_bytes()
    d = seed0()
    d["id"] = "HQ-2024-110"
    s = Stub(d)
    q, e = ingest.from_pdf(pdf, s)
    assert [x.id for x in q] == ["HQ-2024-110"] and s.calls == [(pdf, "application/pdf")]
    assert "live AI model" in ingest.from_pdf(pdf, Stub(None))[1][0]["error"]
    assert ingest.from_pdf(b"hello", s)[1][0]["error"] == "not a PDF file"


def test_add_quotes_upserts(tmp_path):
    conn = connect(str(tmp_path / "x.db"))
    init_db(conn)
    n0 = len(load_quotes(conn))
    q = seed0()
    q["id"] = "HQ-2024-905"
    assert add_quotes(conn, [q]) == 1 and add_quotes(conn, [q]) == 1
    assert len(load_quotes(conn)) == n0 + 1


def test_import_endpoint(api):
    body = {"format": "csv", "content": (S / "quotes_export.csv").read_text()}
    assert api.post("/api/admin/quotes/import", json=body).status_code == 401
    r = api.post("/api/admin/quotes/import", json=body, headers=H)
    assert r.json() == {"imported": 3, "replaced": 0, "errors": []}
    ids = [q["id"] for q in api.get("/api/historical-quotes", headers=H).json()]
    assert len(ids) == 18 and "HQ-2024-102" in ids


def test_import_pdf_mock_and_bad_base64(api):
    pdf = base64.b64encode((S / "legacy_quote.pdf").read_bytes()).decode()
    r = api.post("/api/admin/quotes/import", json={"format": "pdf", "content": pdf}, headers=H).json()
    assert r["imported"] == 0 and "live AI model" in r["errors"][0]["error"]
    assert api.post("/api/admin/quotes/import", json={"format": "pdf", "content": "!!"}, headers=H).status_code == 400


def _q(i, quoted, actual):
    return {"id": i, "line_items": [{"hours": quoted, "actual_hours": actual}]}


def test_risk_flag_threshold():
    assert risk.flags([_q("HQ-1", 10, 11), _q("HQ-2", 10, 11.5)]) == []  # mean 12.5%
    f = risk.flags([_q("HQ-1", 10, 12), _q("HQ-2", 10, 13)])
    assert len(f) == 1 and "25%" in f[0] and "HQ-1" in f[0] and "HQ-2" in f[0]
    assert risk.flags([{"id": "X", "line_items": [{"hours": 10}]}]) == []  # no actuals


def test_nan_total_rejected():
    d = seed0()
    d["id"] = "HQ-2024-906"
    q, e = ingest.from_json(json.dumps([d]).replace(str(d["total_eur"]), "NaN", 1))
    assert q == [] and e[0]["id"] == "HQ-2024-906"


def test_csv_bom():
    q, e = ingest.from_csv("﻿" + (S / "quotes_export.csv").read_text())
    assert (len(q), e) == (3, [])


def test_free_text_screened():
    for k, v in [("title", "Cost EUR 500"), ("description", "mail me@x.com now"), ("title", "call +49 170 1234567")]:
        d = seed0()
        d["id"] = "HQ-2024-907"
        d[k] = v
        q, e = ingest.from_json(json.dumps([d]))
        assert q == [] and "free text" in e[0]["error"]
    d = seed0()
    d["id"] = "HQ-2024-907"
    d["lessons"] = ["see HQ-2025-001"]
    assert ingest.from_json(json.dumps([d]))[0] == []


def test_import_dedupes_and_counts_replaced(api):
    a, b = seed0(), seed0()
    a["id"] = b["id"] = "HQ-2024-908"
    b["title"] = "Second"
    r = api.post("/api/admin/quotes/import", json={"format": "json", "content": json.dumps([a, b, seed0()])}, headers=H).json()
    assert (r["imported"], r["replaced"], r["errors"]) == (2, 1, [])
    got = {q["id"]: q for q in api.get("/api/historical-quotes", headers=H).json()}
    assert got["HQ-2024-908"]["title"] == "Second" and len(got) == 16


def test_import_big_body_needs_token(api):
    body = {"format": "json", "content": "[]" + " " * 100_000}
    assert api.post("/api/admin/quotes/import", json=body).status_code == 413
    assert api.post("/api/admin/quotes/import", json=body, headers={"X-Admin-Token": "wrong"}).status_code == 413
    assert api.post("/api/admin/quotes/import", json=body, headers=H).status_code == 200


def _with_hours(h, qid="HQ-2024-910"):
    from app.policy import totals
    d = seed0()
    d["id"] = qid
    d["line_items"] = [dict(d["line_items"][0], hours=h, actual_hours=None)]
    d["services"] = [d["line_items"][0]["service"]]
    d["total_eur"] = totals([h * d["line_items"][0]["rate"]], d["urgency"])[2]
    return d


def test_import_rejects_line_hours_outside_validator_band():
    q, e = ingest.from_json(json.dumps([_with_hours(120)]))
    assert q == [] and "hours" in e[0]["error"]
    for h in (0.5, 80):
        assert len(ingest.from_json(json.dumps([_with_hours(h)]))[0]) == 1


def test_import_allows_dates_and_standard_refs():
    d = seed0()
    d["id"] = "HQ-2024-911"
    d["description"] = "Revision dated 2024-03-15 per EN 13445-3 2021"
    assert len(ingest.from_json(json.dumps([d]))[0]) == 1


def test_pdf_prompt_uses_policy_numbers():
    from app.policy import RATES, SURCHARGE
    for v in [*RATES.values(), *SURCHARGE.values()]:
        assert str(v) in ingest.PDF_PROMPT


def test_pdf_without_ids_get_unique_free_ids():
    import datetime
    a, b = seed0(), seed0()
    a.pop("id")
    b["id"] = "  "

    class C:
        def extract_json(self, *args):
            return {"quotes": [a, b]}

    taken = {f"HQ-{datetime.date.today().year}-901"}
    q, e = ingest.from_pdf(b"%PDF-x", C(), taken)
    ids = [x.id for x in q]
    assert e == [] and len(set(ids)) == 2 and not set(ids) & taken


def test_imported_seed_correction_survives_restart(tmp_path):
    c = connect(str(tmp_path / "t.db"))
    init_db(c)
    q = next(x for x in load_quotes(c) if x["id"] == "HQ-2025-003")
    add_quotes(c, [dict(q, title="Corrected title")])
    init_db(c)
    assert next(x for x in load_quotes(c) if x["id"] == "HQ-2025-003")["title"] == "Corrected title"


def test_old_two_column_db_still_starts(tmp_path):
    c = connect(str(tmp_path / "old.db"))
    c.execute("CREATE TABLE historical_quotes (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
    c.execute("INSERT INTO historical_quotes VALUES ('HQ-2020-001', '{}')")
    init_db(c)
    assert len(load_quotes(c)) >= 15


def test_labelled_phones_rejected_standard_refs_accepted():
    for txt in ("TEL 0170 1234567", "FAX 030-1234567", "TEL 4917012345678", "AD 4917012345678"):
        d = seed0()
        d["id"] = "HQ-2024-912"
        d["description"] = txt
        assert ingest.from_json(json.dumps([d]))[0] == [], txt
    for txt in ("EN 13445-3 2021", "DIN EN 13445-3 2021"):
        d = seed0()
        d["id"] = "HQ-2024-912"
        d["description"] = txt
        assert len(ingest.from_json(json.dumps([d]))[0]) == 1, txt


def test_link_in_free_text_rejected():
    d = seed0()
    d["id"] = "HQ-2024-907"
    d["lessons"] = ["See www.example-tools.com"]
    q, e = ingest.from_json(json.dumps([d]))
    assert q == [] and "link" in e[0]["error"]

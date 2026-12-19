import os

from fastapi.testclient import TestClient

from app.config import Settings, load_settings
from app.main import create_app

H = {"X-Admin-Token": "demo-admin"}


def body(**kw):
    d = dict(
        name="Test Customer", email="test@example.com", company="Example GmbH", country="Germany",
        services=["FEA_STATIC"], standards=[], inputs=["cad_model", "load_cases", "material_spec", "boundary_conditions"],
        deliverables=["report"], urgency="standard", load_case_bucket="1_2",
        description="Static strength check of a welded bracket under two load cases.",
        consent=True, website="",
    )
    d.update(kw)
    return d


def test_health_reports_mock(api):
    assert api.get("/api/health").json() == {"status": "ok", "llm_mode": "mock"}


def test_complete_inquiry_ready_for_review(api):
    r = api.post("/api/inquiries", json=body())
    assert r.status_code == 200
    j = r.json()
    assert j["status"] == "ready_for_review" and j["inquiry_id"] >= 1 and j["missing_inputs"] == []


def test_missing_inquiry_lists_labels(api):
    j = api.post("/api/inquiries", json=body(inputs=["cad_model"], load_case_bucket=None)).json()
    assert j["status"] == "needs_info"
    assert "Load cases" in j["missing_inputs"]


def test_out_of_scope_inquiry_declined(api):
    j = api.post("/api/inquiries", json=body(services=[], inputs=[], description="Please build a marketing website for our shop.")).json()
    assert j["status"] == "out_of_scope"


def test_customer_response_has_no_price(api):
    r = api.post("/api/inquiries", json=body())
    assert "EUR" not in r.text and "HQ-" not in r.text and "€" not in r.text
    assert "quote" not in r.json()


def test_bad_email_422(api):
    assert api.post("/api/inquiries", json=body(email="nope")).status_code == 422


def test_no_consent_422(api):
    assert api.post("/api/inquiries", json=body(consent=False)).status_code == 422


def test_oversize_description_422(api):
    assert api.post("/api/inquiries", json=body(description="x" * 3001)).status_code == 422


def test_honeypot_not_stored(api):
    j = api.post("/api/inquiries", json=body(website="http://spam.example")).json()
    assert j["inquiry_id"] == 0 and j["status"] == "ready_for_review"
    assert api.get("/api/inquiries", headers=H).json() == []


def test_rate_limit_429(tmp_path):
    c = TestClient(create_app(Settings(llm_mode="mock", db_path=str(tmp_path / "r.db"), rate_limit_per_min=2, admin_token="demo-admin")))
    codes = [c.post("/api/inquiries", json=body()).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert c.post("/api/inquiries", json=body()).json() == {"detail": "Too many requests"}


def test_admin_requires_token(api):
    for url in ("/api/inquiries", "/api/inquiries/1", "/api/historical-quotes"):
        r = api.get(url)
        assert r.status_code == 401 and r.json() == {"detail": "Unauthorized"}


def test_admin_wrong_token_401(api):
    assert api.get("/api/inquiries", headers={"X-Admin-Token": "wrong"}).status_code == 401


def test_admin_bruteforce_429(api):
    codes = [api.get("/api/inquiries", headers={"X-Admin-Token": f"g{i}"}).status_code for i in range(6)]
    assert codes == [401] * 5 + [429]
    assert api.get("/api/inquiries", headers=H).status_code == 429


def test_honeypot_rate_limited(tmp_path):
    c = TestClient(create_app(Settings(llm_mode="mock", db_path=str(tmp_path / "h.db"), rate_limit_per_min=2, admin_token="demo-admin")))
    codes = [c.post("/api/inquiries", json=body(website="spam")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_consent_must_be_strict_bool(api):
    assert api.post("/api/inquiries", json=body(consent="yes")).status_code == 422
    assert api.post("/api/inquiries", json=body(consent=1)).status_code == 422


def test_field_length_caps(api):
    assert api.post("/api/inquiries", json=body(email="a" * 250 + "@b.de")).status_code == 422
    assert api.post("/api/inquiries", json=body(website="x" * 201)).status_code == 422


def test_review_not_frameable_embed_is(api):
    assert api.get("/review").headers["content-security-policy"] == "frame-ancestors 'none'"
    assert "content-security-policy" not in api.get("/embed").headers


def test_admin_token_generated_when_unset(tmp_path, caplog):
    app = create_app(Settings(llm_mode="mock", db_path=str(tmp_path / "w.db"), admin_token=""))
    tok = app.state.settings.admin_token
    assert tok and tok in caplog.text
    assert TestClient(app).get("/api/inquiries", headers={"X-Admin-Token": tok}).status_code == 200


def test_admin_detail_has_validated_quote(api):
    iid = api.post("/api/inquiries", json=body()).json()["inquiry_id"]
    j = api.get(f"/api/inquiries/{iid}", headers=H).json()
    assert j["status"] == "ready_for_review" and j["result"]["violations"] == []
    assert j["result"]["draft"]["quote"]["total"] > 0
    assert api.get("/api/inquiries/999", headers=H).status_code == 404


def test_historical_quotes_endpoint_15(api):
    assert len(api.get("/api/historical-quotes", headers=H).json()) == 15


def test_catalog_labels(api):
    j = api.get("/api/catalog").json()
    assert any(s["code"] == "FEA_STATIC" and s["label"] for s in j["services"])
    assert {u["code"] for u in j["urgency"]} == {"standard", "express", "urgent"}
    assert {"code": "report", "label": "Calculation report"} in j["deliverables"]
    for k in ("services", "inputs", "deliverables", "urgency"):
        assert all(i["label"] != i["code"] for i in j[k])
    assert j["standards"][0] == {"code": "EC3", "label": "Eurocode 3"}


def test_env_file_loaded(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text('# c\n\nADMIN_TOKEN="from-file"\nDB_PATH=x.db\nCORS_ORIGINS=keep\n')
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    monkeypatch.delenv("DB_PATH", raising=False)
    monkeypatch.setenv("CORS_ORIGINS", "real")
    try:
        s = load_settings(f)
        assert (s.admin_token, s.db_path, s.cors_origins) == ("from-file", "x.db", "real")
    finally:  # setdefault wrote to os.environ directly
        os.environ.pop("ADMIN_TOKEN", None)
        os.environ.pop("DB_PATH", None)


def test_body_too_large_413(api):
    r = api.post("/api/inquiries", content=b"x" * 25_000, headers={"Content-Type": "application/json"})
    assert r.status_code == 413


def test_chunked_body_too_large_413(api):
    def gen():
        for _ in range(30):
            yield b"x" * 1000

    r = api.post("/api/inquiries", content=gen(), headers={"Content-Type": "application/json", "Origin": "http://a.example"})
    assert r.status_code == 413 and r.json() == {"detail": "Request too large"}
    assert r.headers["access-control-allow-origin"] == "*"


def test_bad_content_length_400(api):
    r = api.post("/api/inquiries", content=b"{}", headers={"Content-Length": "abc", "Content-Type": "application/json"})
    assert r.status_code == 400


def test_static_pages_served(api):
    for p in ("/demo", "/embed", "/review"):
        r = api.get(p)
        assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff"
    r = api.get("/widget.js")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert api.get("/", follow_redirects=False).headers["location"] == "/demo"


def test_pipeline_crash_returns_503(api, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("kaboom")

    monkeypatch.setattr("app.main.run_pipeline", boom)
    r = api.post("/api/inquiries", json=body())
    assert r.status_code == 503
    assert r.json() == {"detail": "Service temporarily unavailable, please try again"}


def test_whitespace_name_rejected(api):
    assert api.post("/api/inquiries", json=body(name="   ")).status_code == 422


def test_out_of_scope_detail_has_customer_message(api):
    iid = api.post("/api/inquiries", json=body(services=[], inputs=[], description="Please build a marketing website for our shop.")).json()["inquiry_id"]
    assert api.get(f"/api/inquiries/{iid}", headers=H).json()["result"]["customer_message"]


def test_admin_import_wrong_token_big_bodies_lock_out(api):
    big = "x" * 30_000
    codes = [api.post("/api/admin/quotes/import", headers={"X-Admin-Token": "nope"}, json={"format": "json", "content": big}).status_code
             for _ in range(7)]
    assert codes[:5] == [413] * 5 and codes[5:] == [429, 429]
    assert api.get("/api/inquiries", headers=H).status_code == 429  # same lockout


def test_init_db_refreshes_stale_seed_quotes(tmp_path):
    import json

    from app import db

    conn = db.connect(str(tmp_path / "s.db"))
    db.init_db(conn)
    conn.execute("UPDATE historical_quotes SET data = ? WHERE id = 'HQ-2025-001'", (json.dumps({"id": "HQ-2025-001", "stale": True}),))
    conn.commit()
    db.init_db(conn)
    q = next(q for q in db.load_quotes(conn) if q["id"] == "HQ-2025-001")
    assert "stale" not in q and "lessons" in q and len(db.load_quotes(conn)) == 15


def test_app_imports_cleanly_in_fresh_process():
    # guards the catalog <-> policy import cycle that only shows when app.main is imported first
    import subprocess, sys
    for mod in ("app.main", "app.policy", "app.agent", "app.catalog"):
        r = subprocess.run([sys.executable, "-c", f"import {mod}"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


def test_throttle_is_thread_safe(api):
    import sys
    import threading

    errors = []

    def work(n):
        try:
            for j in range(500):
                api.app.state.throttle(f"t{(n + j) % 50}", 10**9)
        except Exception as e:
            errors.append(e)

    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    try:
        ts = [threading.Thread(target=work, args=(i,)) for i in range(8)]
        [t.start() for t in ts]
        [t.join() for t in ts]
    finally:
        sys.setswitchinterval(old)
    assert not errors


def test_drawing_throttle_refuses_before_body(api):
    import base64

    body = {"mime": "image/png", "data_b64": base64.b64encode(b"\x89PNG\r\n\x1a\n").decode()}
    for _ in range(6):
        api.post("/api/intake/parse-drawing", json=body)
    r = api.post("/api/intake/parse-drawing", content=b"{", headers={"Content-Type": "application/json"})
    assert r.status_code == 429  # bad body would be 422 if the handler ran
    assert r.json() == {"detail": "Too many requests"}


def test_nan_body_gives_422_not_500(api, make_inquiry):
    h = {"Content-Type": "application/json"}
    r = api.post("/api/intake/validate", content='{"design_pressure_bar": NaN}', headers=h)
    assert r.status_code == 422
    assert all("input" not in e and "ctx" not in e for e in r.json()["detail"])
    data = make_inquiry().model_dump_json()[:-1] + ', "design_pressure_bar": NaN}'
    assert api.post("/api/inquiries", content=data, headers=h).status_code == 422

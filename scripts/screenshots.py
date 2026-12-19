"""Capture README/report screenshots against a throwaway mock-mode server.

Usage: uv run python scripts/screenshots.py docs/img
"""
import socket
import sys
import tempfile
import threading
import time

import uvicorn
from playwright.sync_api import sync_playwright

sys.path.insert(0, ".")
from app.config import Settings
from app.main import create_app

out = sys.argv[1] if len(sys.argv) > 1 else "docs/img"
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
settings = Settings(llm_mode="mock", db_path=f"{tempfile.mkdtemp()}/shots.db", admin_token="t", rate_limit_per_min=1000)
srv = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning"))
threading.Thread(target=srv.run, daemon=True).start()
deadline = time.monotonic() + 15
while not srv.started:
    if time.monotonic() > deadline:
        sys.exit("server did not start within 15s")
    time.sleep(0.05)
base = f"http://127.0.0.1:{port}"


def fill(pg, desc, service=None, inputs=()):
    pg.goto(base + "/demo")
    pg.wait_for_timeout(600)
    if service:
        pg.get_by_test_id(f"service-{service}").check()
    for i in inputs:
        pg.get_by_test_id(f"input-{i}").check()
    pg.get_by_test_id("field-name").fill("Anna Test")
    pg.get_by_test_id("field-email").fill("anna@example.com")
    pg.get_by_test_id("field-description").fill(desc)
    pg.get_by_test_id("field-consent").check()


def submit(pg):
    pg.get_by_test_id("submit").click()
    pg.get_by_test_id("result").wait_for()
    pg.wait_for_timeout(800)


EMAIL = ("Hi, we need a strength check of a pressure vessel, material S355J2, design pressure 16 bar at 120 C, "
         "two load cases. 2D drawings are available. We would like the report within two weeks. Regards, Anna")


def clip(pg, *ids, pad=12):
    """Screenshot the union box of the given test ids."""
    boxes = [pg.get_by_test_id(i).first.bounding_box() for i in ids]
    sy = pg.evaluate("window.scrollY")
    for b in boxes:
        b["y"] += sy
    x0, y0 = min(b["x"] for b in boxes) - pad, min(b["y"] for b in boxes) - pad
    x1, y1 = max(b["x"] + b["width"] for b in boxes) + pad, max(b["y"] + b["height"] for b in boxes) + pad
    return {"x": max(x0, 0), "y": max(y0, 0), "width": x1 - x0, "height": y1 - y0}


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(base + "/demo")
    pg.wait_for_timeout(800)
    pg.screenshot(path=f"{out}/demo.png", full_page=True)
    # paste an email: rule-based auto-fill with "from your text" badges
    pg.get_by_test_id("paste-text").fill(EMAIL)
    pg.get_by_test_id("paste-fill").click()
    pg.wait_for_timeout(1200)
    pg.screenshot(path=f"{out}/autofill.png", full_page=True, clip=clip(pg, "pillar-material", "pillar-loads"))
    # readiness meter, feedback and quick-reply chips
    pg.screenshot(path=f"{out}/readiness.png", full_page=True, clip=clip(pg, "readiness", "feedback"))
    # advisor panel
    pg.get_by_test_id("advisor-add-0").click()
    pg.screenshot(path=f"{out}/advisor.png", full_page=True, clip=clip(pg, "advisor"))
    # complete inquiry
    fill(pg, "Static strength check of a welded steel bracket, S355, two load cases, 3D model available.", "FEA_STATIC",
         ["cad_model", "load_cases", "material_spec", "boundary_conditions"])
    pg.get_by_test_id("fld-load_case_bucket").select_option("1_2")
    submit(pg)
    pg.get_by_test_id("result").screenshot(path=f"{out}/result.png")
    # missing data
    fill(pg, "Wall thickness verification for a 2 m3 compressed-air receiver, 11 bar operating pressure.", "PRESSURE_VESSEL")
    submit(pg)
    pg.get_by_test_id("result").screenshot(path=f"{out}/missing.png")
    # out of scope
    fill(pg, "Please build a marketing website for our shop.")
    submit(pg)
    pg.get_by_test_id("result").screenshot(path=f"{out}/out_of_scope.png")
    # inquiry that triggers policy lines and the under-quote flag (FEA precedents overran)
    r = pg.request.post(base + "/api/inquiries", data=dict(
        name="Anna Test", email="anna@example.com", company="", country="", services=["FATIGUE"], standards=[],
        inputs=["drawings_2d", "load_cases", "material_spec", "boundary_conditions", "load_spectrum"],
        deliverables=["report", "authority_verification"], load_case_bucket="6_plus", nonlinear_contact=True, target_load_cycles="1e6",
        deliverable_level="auditable", urgency="standard",
        description="Fatigue assessment of a welded crane bracket, 2D drawings only, six load cases, contact at the joints.",
        consent=True, website=""))
    assert r.ok, r.text()
    pg.goto(base + "/review")
    pg.fill("#token", "t")
    pg.click("#load")
    pg.wait_for_timeout(500)
    pg.get_by_role("button", name="Open #").first.click()
    pg.wait_for_timeout(500)
    pg.screenshot(path=f"{out}/review.png", full_page=True)
    m = b.new_page(viewport={"width": 375, "height": 800})
    m.goto(base + "/demo")
    m.wait_for_timeout(800)
    m.screenshot(path=f"{out}/mobile.png")
    b.close()
srv.should_exit = True
print("ok")

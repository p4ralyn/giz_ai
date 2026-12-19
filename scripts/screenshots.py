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


with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1280, "height": 900})
    pg.goto(base + "/demo")
    pg.wait_for_timeout(800)
    pg.screenshot(path=f"{out}/demo.png", full_page=True)
    # complete inquiry
    fill(pg, "Static strength check of a welded steel bracket, S355, two load cases, 3D model available.", "FEA_STATIC",
         ["cad_model", "load_cases", "material_spec", "boundary_conditions"])
    submit(pg)
    pg.get_by_test_id("result").screenshot(path=f"{out}/result.png")
    # missing data, German
    fill(pg, "Fatigue assessment of a welded crane bracket, steel S355, cyclic loading.", "FATIGUE")
    pg.get_by_test_id("lang-toggle").click()
    submit(pg)
    pg.get_by_test_id("result").screenshot(path=f"{out}/de.png")
    # out of scope
    fill(pg, "Please build a marketing website for our shop.")
    submit(pg)
    pg.get_by_test_id("result").screenshot(path=f"{out}/out_of_scope.png")
    # review page
    pg.goto(base + "/review")
    pg.fill("#token", "t")
    pg.click("#load")
    pg.wait_for_timeout(500)
    pg.get_by_role("button", name="Open #").last.click()
    pg.wait_for_timeout(500)
    pg.screenshot(path=f"{out}/review.png", full_page=True)
    m = b.new_page(viewport={"width": 375, "height": 800})
    m.goto(base + "/demo")
    m.wait_for_timeout(800)
    m.screenshot(path=f"{out}/mobile.png")
    b.close()
srv.should_exit = True
print("ok")

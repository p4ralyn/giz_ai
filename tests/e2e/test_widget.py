import json
import re
import socket
import threading
import time

import pytest
import uvicorn
from playwright.sync_api import expect

from app.config import Settings
from app.main import create_app

pytestmark = pytest.mark.e2e

TOKEN = "e2e-token"
LONG = "Static strength check of a welded bracket under two load cases, steel S355."


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    settings = Settings(llm_mode="mock", db_path=str(tmp_path_factory.mktemp("db") / "e2e.db"), rate_limit_per_min=1000, admin_token=TOKEN)
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started, "uvicorn did not start"
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def fill_form(page, inputs, bucket=True):
    # the legacy widget has no load-case bucket control yet: inject it into the submit payload
    def add_bucket(route):
        d = route.request.post_data_json
        d["load_case_bucket"] = "1_2"
        route.continue_(post_data=json.dumps(d))

    if bucket:
        page.route("**/api/inquiries", add_bucket)
    page.get_by_test_id("service-FEA_STATIC").check()
    for code in inputs:
        page.get_by_test_id(f"input-{code}").check()
    page.get_by_test_id("deliverable-report").check()
    page.get_by_test_id("field-name").fill("Erika Test")
    page.get_by_test_id("field-email").fill("erika@example.com")
    page.get_by_test_id("field-description").fill(LONG)
    page.get_by_test_id("field-consent").check()


def test_widget_renders_on_demo(page, live_server):
    page.goto(f"{live_server}/demo")
    expect(page.get_by_test_id("field-name")).to_be_visible()
    expect(page.get_by_test_id("service-FEA_STATIC")).to_be_visible()
    expect(page.get_by_test_id("submit")).to_be_visible()


def test_complete_submission_shows_ack(page, live_server):
    page.goto(f"{live_server}/demo")
    fill_form(page, ["cad_model", "load_cases", "material_spec", "boundary_conditions"])
    page.get_by_test_id("submit").click()
    result = page.get_by_test_id("result")
    expect(result).to_be_visible()
    expect(result).not_to_have_class(re.compile(r"\berr\b"))
    expect(result).to_contain_text("Thank")
    expect(result.locator("li")).to_have_count(0)


def test_customer_ui_shows_no_prices(page, live_server):
    page.goto(f"{live_server}/demo")
    fill_form(page, ["cad_model", "load_cases", "material_spec", "boundary_conditions"])
    page.get_by_test_id("submit").click()
    result = page.get_by_test_id("result")
    expect(result).to_contain_text("Thank")
    text = result.inner_text()
    assert not any(x in text for x in ("€", "EUR", "HQ-"))


def test_missing_submission_lists_items(page, live_server):
    page.goto(f"{live_server}/demo")
    fill_form(page, ["cad_model"], bucket=False)
    page.get_by_test_id("submit").click()
    result = page.get_by_test_id("result")
    expect(result).to_be_visible()
    expect(result.locator("li")).to_have_count(3)


def test_mobile_viewport_single_column(page, live_server):
    page.set_viewport_size({"width": 375, "height": 800})
    page.goto(f"{live_server}/embed")
    name = page.get_by_test_id("field-name")
    expect(name).to_be_visible()
    host = page.locator("inquiry-widget").bounding_box()
    assert host["width"] <= 375
    n, e = name.bounding_box(), page.get_by_test_id("field-email").bounding_box()
    assert e["y"] > n["y"] + n["height"] - 1


def test_review_page_shows_draft(page, live_server):
    body = dict(
        name="Erika Test", email="erika@example.com", company="", country="", services=["FEA_STATIC"],
        standards=[], inputs=["cad_model", "load_cases", "material_spec", "boundary_conditions"],
        deliverables=["report"], load_case_bucket="1_2", urgency="standard", description=LONG, consent=True, website="",
    )
    assert page.request.post(f"{live_server}/api/inquiries", data=body).ok
    page.goto(f"{live_server}/review")
    page.locator("#token").fill(TOKEN)
    page.locator("#load").click()
    page.get_by_role("button", name=re.compile("Open #")).first.click()
    expect(page.get_by_text("DRAFT", exact=False).first).to_be_visible()
    expect(page.get_by_text("Validator: passed")).to_be_visible()

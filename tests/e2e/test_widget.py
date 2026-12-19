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
    page.get_by_test_id("service-FEA_STATIC").check()
    for code in inputs:
        page.get_by_test_id(f"input-{code}").check()
    page.get_by_test_id("deliverable-report").check()
    page.get_by_test_id("fld-load_case_bucket").select_option("1_2")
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
    fill_form(page, ["cad_model"])
    page.get_by_test_id("submit").click()
    result = page.get_by_test_id("result")
    expect(result).to_be_visible()
    expect(result.locator("li")).to_have_count(2)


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


def mock_new_endpoints(page):
    page.route("**/api/intake/parse-text", lambda r: r.fulfill(json={
        "state": {"services": ["PRESSURE_VESSEL"], "material_grade": "S355J2", "design_pressure_bar": 16},
        "provenance": {"material_grade": "nl_text", "design_pressure_bar": "nl_text"},
        "hints": ["Please confirm the design temperature"], "llm": "mock"}))


def test_readiness_updates_and_quick_reply_sets_field(page, live_server):
    mock_new_endpoints(page)
    page.goto(f"{live_server}/demo")
    meter = page.get_by_test_id("readiness")
    expect(meter).to_have_attribute("data-readiness", "INCOMPLETE")
    page.get_by_test_id("service-FEA_STATIC").check()
    chip = page.get_by_test_id("fb-material_grade").get_by_role("button", name="S355J2")
    chip.click()
    expect(page.get_by_test_id("fld-material_grade")).to_have_value("S355J2")
    expect(page.get_by_test_id("fb-material_grade")).to_have_count(0)


def test_readiness_transitions_after_filling_required(page, live_server):
    page.goto(f"{live_server}/demo")
    meter = page.get_by_test_id("readiness")
    expect(meter).to_have_attribute("data-readiness", "INCOMPLETE")
    fill_form(page, ["cad_model", "load_cases", "material_spec", "boundary_conditions"])
    expect(meter).to_have_attribute("data-readiness", re.compile("BUDGETARY_READY|FIXED_QUOTE_READY"))


def test_assume_toggle_shows_assumption(page, live_server):
    mock_new_endpoints(page)
    page.goto(f"{live_server}/demo")
    fill_form(page, ["cad_model", "boundary_conditions"])
    page.get_by_test_id("assume-material_grade").check()
    expect(page.get_by_test_id("fld-material_grade")).to_be_disabled()
    page.get_by_test_id("submit").click()
    expect(page.get_by_test_id("result-assumptions")).to_contain_text("Material")
    expect(page.get_by_test_id("result-readiness")).to_be_visible()


def test_paste_text_fills_form_with_badge(page, live_server):
    mock_new_endpoints(page)
    page.goto(f"{live_server}/demo")
    page.get_by_test_id("paste-text").fill("Pressure vessel in S355J2 at 16 bar")
    page.get_by_test_id("paste-fill").click()
    expect(page.get_by_test_id("fld-material_grade")).to_have_value("S355J2")
    expect(page.get_by_test_id("fld-design_pressure_bar")).to_have_value("16")
    expect(page.get_by_text("from your text").first).to_be_visible()
    expect(page.get_by_test_id("hints")).to_contain_text("design temperature")


def test_advisor_add_to_scope(page, live_server):
    bodies = []
    page.on("request", lambda r: bodies.append(r.post_data) if r.url.endswith("/api/inquiries") and r.method == "POST" else None)
    page.goto(f"{live_server}/demo")
    page.get_by_test_id("service-FEA_STATIC").check()
    add = page.get_by_test_id("advisor-add-0")
    expect(add).to_be_visible()
    expect(add).to_have_text("+ Add to scope")
    add.click()
    expect(add).to_have_text("Added")
    fill_form(page, ["cad_model", "load_cases", "material_spec", "boundary_conditions"])
    page.get_by_test_id("submit").click()
    expect(page.get_by_test_id("result")).to_be_visible()
    sent = json.loads(bodies[0])
    assert len(sent["extra_scope"]) == 1 and sent["extra_scope"][0]


def test_review_has_print_button_and_policy_marks(page, live_server):
    body = dict(
        name="Erika Test", email="erika@example.com", company="", country="", services=["FEA_STATIC"],
        standards=[], inputs=["cad_model", "drawings_2d", "load_cases", "material_spec", "boundary_conditions"],
        deliverables=["report"], load_case_bucket="6_plus", urgency="standard", description=LONG, consent=True, website="",
    )
    assert page.request.post(f"{live_server}/api/inquiries", data=body).ok
    page.goto(f"{live_server}/review")
    page.locator("#token").fill(TOKEN)
    page.locator("#load").click()
    page.get_by_role("button", name=re.compile("Open #")).first.click()
    expect(page.get_by_test_id("print-quote")).to_be_visible()
    expect(page.get_by_test_id("readiness")).to_be_visible()
    expect(page.get_by_test_id("policy-line").first).to_have_text("policy adjustment")


def test_description_typed_last_updates_meter(page, live_server):
    page.goto(f"{live_server}/demo")
    fill_form(page, ["cad_model", "load_cases", "material_spec", "boundary_conditions"])
    page.get_by_test_id("field-description").fill("")
    page.get_by_test_id("field-description").press_sequentially(LONG)
    expect(page.get_by_test_id("readiness")).to_have_attribute("data-readiness", re.compile("BUDGETARY_READY|FIXED_QUOTE_READY"))
    expect(page.get_by_test_id("fb-project_description")).to_have_count(0)


def test_paste_text_fills_empty_description(page, live_server):
    mock_new_endpoints(page)
    page.goto(f"{live_server}/demo")
    page.get_by_test_id("paste-text").fill("Pressure vessel in S355J2 at 16 bar")
    page.get_by_test_id("paste-fill").click()
    expect(page.get_by_test_id("field-description")).to_have_value("Pressure vessel in S355J2 at 16 bar")


def test_drawing_upload_in_mock_mode_shows_live_ai_hint(page, live_server):
    page.goto(f"{live_server}/demo")
    page.get_by_test_id("drawing-file").set_input_files("data/samples/drawing_bracket.png")
    expect(page.get_by_test_id("hints")).to_contain_text("needs the live AI model")


def test_out_of_range_value_flagged_live(page, live_server):
    page.goto(f"{live_server}/demo")
    page.get_by_test_id("service-PRESSURE_VESSEL").check()
    inp = page.get_by_test_id("fld-design_pressure_bar")
    inp.click()
    inp.fill("1200")
    item = page.get_by_test_id("fb-invalid-design_pressure_bar")
    expect(item).to_be_visible(timeout=2000)
    expect(inp).to_be_focused()
    expect(inp).to_have_class(re.compile("bad"))
    inp.fill("16")
    expect(item).to_have_count(0, timeout=2000)
    expect(inp).not_to_have_class(re.compile("bad"))


def test_unticked_inferred_meter_keeps_services_blocker_and_hides_dead_chips(page, live_server):
    page.goto(f"{live_server}/demo")
    page.get_by_test_id("field-description").fill("Fatigue assessment of a welded crane runway beam, 2 million cycles")
    expect(page.get_by_test_id("fb-services")).to_be_visible()
    expect(page.get_by_test_id("fb-target_load_cycles")).to_be_visible()
    expect(page.get_by_test_id("qr-material_grade-0")).to_be_visible()  # field shown for every service
    expect(page.locator('[data-testid^="qr-target_load_cycles-"], [data-testid^="qr-load_case_bucket-"]')).to_have_count(0)

import copy

import pytest

from app import db, policy
from app.agent import run_pipeline
from app.catalog import FIELDS
from app.intake import assess
from app.llm.mock import MockClient
from app.models import IntakeDraft
from app.validator import validate
from tests.test_validator import _line, check, good  # noqa: F401  (good = fixture)

QUOTES = None


def quotes():
    global QUOTES
    if QUOTES is None:
        conn = db.connect(":memory:")
        db.init_db(conn)
        QUOTES = db.load_quotes(conn)
    return QUOTES


# per service: complete payload -> nothing missing; dropping the depth field -> exactly that code missing
COMPLETE = {
    "FEA_STATIC": dict(inputs=["cad_model"], material_grade="S355J2", load_case_bucket="1_2", support_description="fixed base"),
    "FATIGUE": dict(inputs=["cad_model"], material_grade="S355J2", load_case_bucket="1_2", target_load_cycles="1e7"),
    "STEEL_EC3": dict(inputs=["drawings_2d", "cad_model"], material_grade="S355J2", load_case_bucket="1_2", support_description="pinned"),
    "PRESSURE_VESSEL": dict(inputs=["drawings_2d", "cad_model", "operating_conditions"], standards=["EN13445"], material_grade="P265GH",
                            design_pressure_bar=10, design_temp_c=120),
    "MODAL": dict(inputs=["cad_model"], material_grade="S355J2", support_description="fixed", frequency_range_hz="0-500"),
    "THERMAL": dict(inputs=["cad_model", "operating_conditions"], material_grade="S355J2", thermal_regime="steady", design_temp_c=80),
}
DESC = "A sufficiently detailed project description for the check."


def draft(service, **kw):
    d = dict(services=[service], deliverable_level="standard", description=DESC, **COMPLETE[service])
    d.update(kw)
    return IntakeDraft(**d)


@pytest.mark.parametrize("service", COMPLETE)
def test_complete_service_has_nothing_missing(service):
    i = assess(draft(service))
    assert i.missing == [] and i.readiness == "FIXED_QUOTE_READY" and i.completion_pct == 100


@pytest.mark.parametrize("service", COMPLETE)
def test_each_required_depth_field_is_enforced(service):
    for code, f in FIELDS.items():
        d = COMPLETE[service]
        if code == "pressure_standard":
            if service != "PRESSURE_VESSEL":
                continue
            kw = dict(standards=[])
        elif code in d:
            kw = {code: "" if code in ("material_grade", "support_description", "frequency_range_hz", "target_load_cycles") else None}
        else:
            continue
        i = assess(draft(service, **kw))
        assert i.missing == [code], (service, code)
        assert i.readiness == "INCOMPLETE"


def test_deliverable_level_required_for_all_services():
    assert assess(draft("MODAL", deliverable_level=None)).missing == ["deliverable_level"]


def test_legacy_ticks_satisfy_overlapping_fields():
    i = assess(IntakeDraft(services=["FEA_STATIC"], description=DESC, deliverables=["report"], load_case_bucket="1_2",
                           inputs=["cad_model", "material_spec", "boundary_conditions"]))
    assert i.missing == []


def test_ticks_do_not_replace_load_case_bucket_or_cycles():
    i = assess(IntakeDraft(services=["FEA_STATIC", "FATIGUE"], description=DESC, deliverables=["report"],
                           inputs=["cad_model", "load_cases", "load_spectrum", "material_spec", "boundary_conditions"]))
    assert i.missing == ["load_case_bucket", "target_load_cycles"] and i.readiness == "INCOMPLETE"


def test_pressure_vessel_tick_does_not_replace_design_pressure():
    d = draft("PRESSURE_VESSEL", design_pressure_bar=None)
    assert assess(d).missing == ["design_pressure_bar"]


def test_tri_state_assumed_is_not_missing_and_yields_text():
    i = assess(draft("FEA_STATIC", material_grade="", assume=["material_grade"]))
    assert i.missing == []
    assert i.assumptions == ["Material grade unconfirmed — engineer assumes S355J2 structural steel pending confirmation"]
    assert i.readiness == "BUDGETARY_READY" and 0 < i.completion_pct < 100


def test_missing_feedback_has_chips_and_assume_option():
    i = assess(draft("FEA_STATIC", load_case_bucket=None))
    fb = next(f for f in i.feedback if f["field"] == "load_case_bucket")
    assert fb["severity"] == "blocker" and fb["pillar"] == "loads"
    labels = [c["label"] for c in fb["quick_replies"]]
    assert "1–2 load cases" in labels and "3–5 load cases" in labels
    assert {"label": "Not sure — engineer to propose", "field": "load_case_bucket", "assume": True} in fb["quick_replies"]
    assert i.missing_labels == ["Load cases"]


def test_two_d_only_warns_cad_rebuild_and_adds_hours():
    inq = draft("FEA_STATIC", inputs=["drawings_2d"])
    i = assess(inq)
    assert i.missing == [] and i.readiness == "BUDGETARY_READY"
    assert any(f["severity"] == "warning" and f["field"] == "cad_model" for f in i.feedback)
    adj = policy.adjustments(inq)
    assert [(a["role"], a["hours"], a["source_quote_ids"]) for a in adj] == [("engineer", 6, ["POLICY"])]


def test_sketch_plus_auditable_is_two_phase():
    i = assess(draft("FEA_STATIC", inputs=["sketch"], deliverable_level="auditable"))
    assert i.two_phase and i.readiness == "BUDGETARY_READY"
    assert not assess(draft("FEA_STATIC", inputs=["sketch"])).two_phase
    assert not assess(draft("FEA_STATIC", inputs=["sketch", "cad_model"], deliverable_level="auditable")).two_phase


def test_no_services_is_incomplete_with_zero_pct():
    i = assess(IntakeDraft())
    assert i.readiness == "INCOMPLETE" and i.completion_pct == 0


def test_readiness_transitions():
    assert assess(draft("FEA_STATIC", load_case_bucket=None)).readiness == "INCOMPLETE"
    assert assess(draft("FEA_STATIC", load_case_bucket=None, assume=["load_case_bucket"])).readiness == "BUDGETARY_READY"
    assert assess(draft("FEA_STATIC")).readiness == "FIXED_QUOTE_READY"


def test_adjustment_hours_table():
    def lines(**kw):
        inq = draft("FEA_STATIC", **kw)
        return {a["task"]: (a["role"], a["hours"]) for a in policy.adjustments(inq)}
    assert list(lines(load_case_bucket="3_5").values()) == [("engineer", 8)]
    assert list(lines(load_case_bucket="6_plus").values()) == [("engineer", 20)]
    assert list(lines(nonlinear_contact=True).values()) == [("senior_engineer", 10)]
    assert sorted(lines(deliverable_level="auditable").values()) == [("documentation", 8), ("senior_engineer", 4)]
    assert lines() == {}


# validator: POLICY handling and rule 10
def _with_policy(good, **kw):
    inq, d = good
    inq = inq.model_copy(update=kw)
    d = copy.deepcopy(d)
    d["quote"]["line_items"] += policy.adjustments(inq)
    return inq, d


def test_policy_lines_accepted_when_exact(good):
    inq, d = _with_policy(good, load_case_bucket="3_5")
    sub, pct, total = policy.totals([li["amount"] for li in d["quote"]["line_items"]], inq.urgency)
    d["quote"].update(subtotal=sub, total=total)
    assert check((inq, d)) == []


def test_policy_line_rejected_when_not_an_adjustment(good):
    inq, d = good
    d = copy.deepcopy(d)
    d["quote"]["line_items"].append(_line("Free extra", "FEA_STATIC", "engineer", 5, ["POLICY"]))
    d["quote"]["subtotal"] = d["quote"]["total"] = sum(li["amount"] for li in d["quote"]["line_items"])
    assert any(v.startswith("policy:") for v in check((inq, d)))


def _policy_draft(good, mutate):
    inq, d = _with_policy(good, load_case_bucket="3_5")
    mutate(d["quote"]["line_items"])
    d["quote"]["subtotal"] = d["quote"]["total"] = sum(li["amount"] for li in d["quote"]["line_items"])
    return check((inq, d))


def test_policy_duplicate_line_rejected(good):
    assert any(v.startswith("policy:") for v in _policy_draft(good, lambda li: li.append(dict(li[-1]))))


def test_policy_omitted_required_line_rejected(good):
    assert any(v.startswith("policy:") for v in _policy_draft(good, lambda li: li.pop()))


def test_policy_wrong_hours_rejected(good):
    def bump(li):
        li[-1]["hours"] = 4
        li[-1]["amount"] = 4 * li[-1]["rate"]
    assert any(v.startswith("policy:") for v in _policy_draft(good, bump))


def test_rule_10_assumption_must_be_in_quote(good):
    inq, d = good
    inq = inq.model_copy(update={"inputs": ["cad_model", "load_cases", "boundary_conditions"], "assume": ["material_grade"]})
    assert any(v.startswith("assumptions:") for v in check((inq, d)))
    d = copy.deepcopy(d)
    d["quote"]["assumptions"] = assess(inq).assumptions
    assert check((inq, d)) == []


# pipeline
def test_pipeline_appends_adjustments_and_recomputes_totals(make_inquiry):
    inq = make_inquiry(load_case_bucket="6_plus", nonlinear_contact=True, urgency="express",
                       deliverable_level="auditable", inputs=["drawings_2d", "material_spec", "boundary_conditions"])
    res = run_pipeline(inq, quotes(), MockClient())
    q = res.draft["quote"]
    pol = [li for li in q["line_items"] if li["source_quote_ids"] == ["POLICY"]]
    assert sorted(li["hours"] for li in pol) == [4, 6, 8, 10, 20]
    sub = round(sum(li["amount"] for li in q["line_items"]), 2)
    assert q["subtotal"] == sub and q["total"] == round(sub * 1.2, 2)
    assert res.violations == [] and not res.fallback_used
    assert res.readiness == "BUDGETARY_READY"


def test_pipeline_merges_assumptions_and_two_phase(make_inquiry):
    inq = make_inquiry(inputs=["sketch", "boundary_conditions", "material_spec"], deliverable_level="auditable",
                       load_case_bucket=None, assume=["load_case_bucket"])
    res = run_pipeline(inq, quotes(), MockClient())
    assert res.two_phase and res.violations == []
    assert set(res.assumptions) <= set(res.draft["quote"]["assumptions"])
    assert any("Two-phase" in a for a in res.draft["quote"]["assumptions"])
    assert any("two-phase" in c["step"].lower() for c in res.draft["checklist"])
    rec = res.record()
    assert rec["readiness"] == "BUDGETARY_READY" and rec["assumptions"] and rec["risk_flags"] == []


def test_pipeline_strips_model_added_policy_lines(make_inquiry):
    inq = make_inquiry(load_case_bucket="3_5")

    class Greedy(MockClient):
        name = "greedy"

        def generate_draft(self, ctx):
            d = super().generate_draft(ctx)
            d["quote"]["line_items"].append(_line("Extra", "FEA_STATIC", "engineer", 99, ["POLICY"]))
            return d

    res = run_pipeline(inq, quotes(), Greedy())
    pol = [li for li in res.draft["quote"]["line_items"] if li["source_quote_ids"] == ["POLICY"]]
    assert len(pol) == 1 and pol[0]["hours"] == 8 and res.violations == []


# API
def test_validate_endpoint(api):
    r = api.post("/api/intake/validate", json={"services": ["FEA_STATIC"]})
    assert r.status_code == 200
    j = r.json()
    assert j["readiness"] == "INCOMPLETE" and "material_grade" in j["missing"]
    assert len(j["missing"]) == len(j["missing_labels"]) and j["two_phase"] is False
    assert all({"severity", "pillar", "field", "message", "quick_replies"} <= set(f) for f in j["feedback"])
    assert 0 <= j["completion_pct"] <= 100


def test_validate_endpoint_empty_body_and_bad_value(api):
    assert api.post("/api/intake/validate", json={}).status_code == 200
    assert api.post("/api/intake/validate", json={"design_pressure_bar": -1}).status_code == 422


def test_validate_is_rate_limited(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app
    c = TestClient(create_app(Settings(llm_mode="mock", db_path=str(tmp_path / "r.db"), rate_limit_per_min=2, admin_token="t")))
    codes = [c.post("/api/intake/validate", json={}).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429


def test_catalog_lists_fields(api):
    f = {x["code"]: x for x in api.get("/api/catalog").json()["fields"]}
    assert f["load_case_bucket"]["kind"] == "select" and f["design_pressure_bar"]["unit"] == "bar"
    assert f["material_grade"]["services"] == "all"


def test_inquiry_response_has_readiness_and_assumptions(api):
    from tests.test_api import body
    j = api.post("/api/inquiries", json=body(deliverables=[], deliverable_level="standard", load_case_bucket="1_2",
                                             assume=["material_grade"], inputs=["cad_model", "boundary_conditions"])).json()
    assert j["readiness"] == "BUDGETARY_READY" and len(j["assumptions"]) == 1
    assert "S355J2" not in j["customer_message"]


def test_size_guard_per_path(api):
    big = "x" * 30_000
    h = {"content-type": "application/json"}
    assert api.post("/api/intake/validate", content=big, headers=h).status_code == 413
    # 30 KB passes the 8 MB guard (route may still 404/405/422 until it exists)
    assert api.post("/api/intake/parse-drawing", content=big, headers=h).status_code != 413
    assert api.post("/api/intake/parse-drawing", content="{}", headers=h | {"content-length": "9000000"}).status_code == 413


def test_seed_quotes_have_actual_hours_and_lessons():
    qs = quotes()
    assert all(li["actual_hours"] > 0 for q in qs for li in q["line_items"])
    assert all(1 <= len(q["lessons"]) <= 2 for q in qs)
    over = [q for q in qs if sum(li["actual_hours"] for li in q["line_items"]) / sum(li["hours"] for li in q["line_items"]) >= 1.15]
    assert 4 <= len(over) <= 6


def test_extract_json_mock_none_and_gemini_stub():
    import json
    from types import SimpleNamespace

    from app.llm.gemini import GeminiClient
    assert MockClient().extract_json("p", {}) is None
    seen = {}

    def gen(**kw):
        seen.update(kw)
        return SimpleNamespace(text=json.dumps({"a": 1}))

    c = GeminiClient("k", "m", _client=SimpleNamespace(models=SimpleNamespace(generate_content=gen)))
    assert c.extract_json("prompt", {"type": "object"}) == {"a": 1} and seen["contents"] == "prompt"


def test_pressure_vessel_values_satisfy_operating_conditions_and_drawings_need_no_rebuild():
    inq = draft("PRESSURE_VESSEL", inputs=["drawings_2d"])  # no operating_conditions tick, no CAD
    i = assess(inq)
    assert "operating_conditions" not in i.missing and i.missing == []
    assert not policy.needs_cad_rebuild(inq) and i.readiness == "FIXED_QUOTE_READY"
    assert not any(f["field"] == "cad_model" for f in i.feedback) and policy.adjustments(inq) == []


def test_sketch_always_rebuilds_but_drawings_only_when_service_needs_cad():
    assert policy.needs_cad_rebuild(draft("PRESSURE_VESSEL", inputs=["sketch"]))
    assert policy.needs_cad_rebuild(draft("FEA_STATIC", inputs=["drawings_2d"]))
    assert not policy.needs_cad_rebuild(draft("STEEL_EC3", inputs=["drawings_2d"]))
    assert not policy.needs_cad_rebuild(draft("FEA_STATIC", inputs=["drawings_2d", "existing_fea"]))


def test_validate_infers_services_when_none_ticked(api):
    from app.rules import infer_services
    desc = "Fatigue assessment of a welded crane runway beam, 2 million cycles"
    j = api.post("/api/intake/validate", json={"description": desc}).json()
    assert j["feedback"][0]["field"] == "services" and j["feedback"][0]["severity"] == "blocker"
    d = IntakeDraft(description=desc)
    a = assess(d.model_copy(update={"services": infer_services(d, quotes())}))
    assert (j["readiness"], j["completion_pct"], j["missing"]) == (a.readiness, a.completion_pct, a.missing)


def test_validate_out_of_scope_keeps_services_blocker(api):
    j = api.post("/api/intake/validate", json={"description": "Please build a website for our shop"}).json()
    assert any(f["field"] == "services" and f["severity"] == "blocker" for f in j["feedback"])

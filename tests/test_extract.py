import base64

import pytest

from app import extract

TEXT = ("Welded bracket from S355J2, pump motor mounted outdoors, 4 load cases, 11 bar at 120 °C, "
        "2 million cycles, 10-200 Hz, STEP model and PDF drawing, EN 13445, urgent.")


class Stub:
    name = "gemini"

    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def extract_json(self, prompt, schema, file_bytes=None, mime=None):
        self.calls.append((prompt, file_bytes, mime))
        if self.exc:
            raise self.exc
        return self.result


class Mock:
    name = "mock"

    def extract_json(self, *a, **k):
        return None


def test_rule_based_fields_and_hints():
    f, h = extract.rule_based(TEXT)
    assert f["material_grade"] == "S355J2" and f["design_pressure_bar"] == 11 and f["design_temp_c"] == 120
    assert f["load_case_bucket"] == "3_5" and f["target_load_cycles"] == "2 million" and f["frequency_range_hz"] == "10-200 Hz"
    assert {"cad_model", "drawings_2d"} <= set(f["inputs"]) and f["standards"] == ["EN13445"] and f["urgency"] == "urgent"
    assert any("vibration" in x for x in h) and any("additional load cases" in x for x in h) and any("fatigue" in x for x in h)


def test_rule_based_quiet_on_plain_text():
    assert extract.rule_based("hello")[1] == []


def test_merge_never_overwrites_user_form_or_unowned_values():
    cur = {"material_grade": "S235", "design_temp_c": 50.0, "design_pressure_bar": None, "services": ["FEA_STATIC"]}
    state, prov = extract.merge(cur, {"material_grade": "S355J2", "design_temp_c": 99.0, "design_pressure_bar": 11.0,
                                      "services": ["FATIGUE", "FEA_STATIC"]}, {"design_temp_c": "user_form"}, "nl_text")
    assert state["material_grade"] == "S235" and state["design_temp_c"] == 50.0  # no provenance + value = user-owned
    assert state["design_pressure_bar"] == 11.0 and prov["design_pressure_bar"] == "nl_text"
    assert state["services"] == ["FEA_STATIC", "FATIGUE"] and prov["services"] == "nl_text"


def test_merge_can_replace_earlier_ai_value_and_default_urgency():
    state, prov = extract.merge({"material_grade": "A", "urgency": "standard"}, {"material_grade": "B", "urgency": "urgent"},
                                {"material_grade": "nl_text"}, "vision_drawing")
    assert state["material_grade"] == "B" and state["urgency"] == "urgent" and prov["material_grade"] == "vision_drawing"


def test_gemini_path_validates_and_merges_hints():
    stub = Stub({"material_grade": "1.4571", "design_pressure_bar": 11, "design_temp_c": 9999, "services": ["PRESSURE_VESSEL", "BOGUS"],
                 "load_case_bucket": "many", "hints": ["Check nozzle loads"]})
    f, h = extract.from_text("pump vessel", stub)
    assert f == {"material_grade": "1.4571", "design_pressure_bar": 11, "services": ["PRESSURE_VESSEL"]}
    assert h[0] == "Check nozzle loads" and any("vibration" in x for x in h)
    assert "pump vessel" in stub.calls[0][0]


def test_text_falls_back_when_mock_or_error():
    assert extract.from_text(TEXT, Mock())[0]["material_grade"] == "S355J2"
    f, h = extract.from_text(TEXT, Stub(exc=RuntimeError("busy")))
    assert f["material_grade"] == "S355J2" and extract.AI_DOWN in h


def test_drawing_paths():
    assert extract.from_drawing(b"x", "image/png", Mock()) == ({}, [extract.NO_AI_DRAWING])
    assert extract.from_drawing(b"x", "image/png", Stub(exc=RuntimeError()))[1] == [extract.NO_AI_DRAWING]
    stub = Stub({"material_grade": "S355J2", "inputs": ["load_cases"], "hints": ["Weld a4"]})
    f, h = extract.from_drawing(b"%PDF", "application/pdf", stub)
    assert f["inputs"] == ["load_cases", "drawings_2d"] and h == ["Weld a4"] and stub.calls[0][1:] == (b"%PDF", "application/pdf")


def _b64(b):
    return base64.b64encode(b).decode()


def test_parse_text_route_mock(api):
    r = api.post("/api/intake/parse-text", json={"text": TEXT, "current": {"material_grade": "S235"}}).json()
    assert r["llm"] == "mock" and r["state"]["material_grade"] == "S235" and r["state"]["design_pressure_bar"] == 11
    assert r["provenance"]["design_pressure_bar"] == "nl_text" and "material_grade" not in r["provenance"] and r["hints"]


def test_parse_text_route_limits(api):
    assert api.post("/api/intake/parse-text", json={"text": "x" * 5001}).status_code == 422


def test_parse_drawing_route_mock_hint(api):
    r = api.post("/api/intake/parse-drawing", json={"filename": "a.png", "mime": "image/png", "data_b64": _b64(b"\x89PNG....")})
    assert r.status_code == 200 and r.json()["hints"] == [extract.NO_AI_DRAWING]


def test_parse_drawing_route_gemini_stub(api):
    api.app.state.client = Stub({"material_grade": "S355J2", "hints": []})
    r = api.post("/api/intake/parse-drawing", json={"mime": "application/pdf", "data_b64": _b64(b"%PDF-1.4"), "current": {}}).json()
    assert r["state"]["material_grade"] == "S355J2" and r["provenance"]["material_grade"] == "vision_drawing"
    assert r["state"]["inputs"] == ["drawings_2d"] and r["llm"] == "gemini"


@pytest.mark.parametrize("mime,data,code", [
    ("text/plain", b"%PDF", 400),
    ("application/pdf", b"\x89PNG....", 400),
    ("image/png", b"%PDF", 400),
    ("image/jpeg", b"\xff\xd8\xff\xe0", 200),
    ("image/png", b"\x89PNG" + b"0" * 7_500_000, 413),
])
def test_parse_drawing_route_rejects(api, mime, data, code):
    assert api.post("/api/intake/parse-drawing", json={"mime": mime, "data_b64": _b64(data)}).status_code == code


def test_parse_drawing_bad_base64(api):
    assert api.post("/api/intake/parse-drawing", json={"mime": "image/png", "data_b64": "!!!"}).status_code == 400


def test_sample_files_exist():
    from pathlib import Path
    d = Path(__file__).resolve().parent.parent / "data" / "samples"
    assert (d / "drawing_bracket.png").read_bytes().startswith(b"\x89PNG") and (d / "drawing_vessel.pdf").read_bytes().startswith(b"%PDF")

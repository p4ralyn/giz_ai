from app.intake import assess
from app.rules import is_in_scope


def test_missing_fields_per_case(make_inquiry):
    pv_inputs = ["drawings_2d", "operating_conditions", "material_spec"]
    depth = dict(design_pressure_bar=10, design_temp_c=100)
    cases = [
        ("complete fea", make_inquiry(), []),
        ("fea load cases", make_inquiry(inputs=["cad_model", "material_spec", "boundary_conditions"], load_case_bucket=None), ["load_case_bucket"]),
        ("pv needs standard", make_inquiry(services=["PRESSURE_VESSEL"], inputs=pv_inputs, **depth), ["pressure_standard"]),
        ("pv with standard", make_inquiry(services=["PRESSURE_VESSEL"], standards=["EN13445"], inputs=pv_inputs, **depth), []),
        ("multi service", make_inquiry(services=["FATIGUE", "MODAL"], inputs=["cad_model"], load_case_bucket=None),
         ["material_grade", "load_case_bucket", "frequency_range_hz", "target_load_cycles", "support_description"]),
        ("short description", make_inquiry(description="Please check my bracket"), ["project_description"]),
        ("pv tick not pressure", make_inquiry(services=["PRESSURE_VESSEL"], standards=["EN13445"], design_temp_c=100, inputs=pv_inputs),
         ["design_pressure_bar"]),
    ]
    for cid, inq, want in cases:
        got = assess(inq).missing
        assert got == want, f"{cid}: {got!r}"


def test_scope_detection(make_inquiry):
    out = {
        "website": "Please build me a website for my company",
        "manufacturing": "We need manufacturing of 500 steel brackets",
        "gibberish": "asdf qwer zxcv lorem ipsum",
    }
    for cid, text in out.items():
        assert not is_in_scope(make_inquiry(services=[], description=text)), cid
    for text in [
        "Stresses in a welded steel frame need a calculation",
        "Fatigue lifetime of a drive shaft under alternating load",
        "Eigenfrequency analysis of a fan housing at operating speed",
        "application stress analysis of a bracket",
    ]:
        assert is_in_scope(make_inquiry(services=[], description=text)), text
    assert is_in_scope(make_inquiry(description="Also a website and app about production of this part")), "ticked service wins"


def test_infer_services_keyword_quote_fallback_and_empty():
    from app.models import IntakeDraft
    from app.retrieval import retrieve
    from app.rules import infer_services
    from tests.test_intake import quotes
    assert infer_services(IntakeDraft(description="Fatigue check of welds"), quotes()) == ["FATIGUE"]
    d = IntakeDraft(description="Bracket for a crane hook assembly")
    assert infer_services(d, []) == []
    assert infer_services(d, quotes()) == list(retrieve(d, quotes(), k=1)[0]["services"])


def test_keywords_cover_temperature_and_life_phrasing():
    from app.rules import keyword_services
    assert "THERMAL" in keyword_services("Temperature distribution in an electronics housing")
    assert "FATIGUE" in keyword_services("Remaining service life estimation of a crane hook")
    assert keyword_services("Pressure vessel, design temperature 200 °C, design pressure 16 bar, life 20 years") == ["PRESSURE_VESSEL"]

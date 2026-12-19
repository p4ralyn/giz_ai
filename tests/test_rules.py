import pytest

from app.intake import assess
from app.rules import is_in_scope


def test_complete_fea_has_no_missing(make_inquiry):
    assert assess(make_inquiry()).missing == []


def test_fea_missing_load_cases(make_inquiry):
    inq = make_inquiry(inputs=["cad_model", "material_spec", "boundary_conditions"], load_case_bucket=None)
    assert assess(inq).missing == ["load_case_bucket"]


def test_pressure_vessel_needs_standard(make_inquiry):
    inputs = ["drawings_2d", "operating_conditions", "material_spec"]
    depth = dict(design_pressure_bar=10, design_temp_c=100)
    inq = make_inquiry(services=["PRESSURE_VESSEL"], inputs=inputs, **depth)
    assert assess(inq).missing == ["pressure_standard"]
    inq = make_inquiry(services=["PRESSURE_VESSEL"], standards=["EN13445"], inputs=inputs, **depth)
    assert assess(inq).missing == []


def test_multi_service_partial_missing(make_inquiry):
    inq = make_inquiry(services=["FATIGUE", "MODAL"], inputs=["cad_model"], load_case_bucket=None)
    assert assess(inq).missing == ["material_grade", "load_case_bucket", "frequency_range_hz", "target_load_cycles", "support_description"]


def test_short_description_flagged(make_inquiry):
    assert assess(make_inquiry(description="Please check my bracket")).missing == ["project_description"]


def test_website_request_out_of_scope(make_inquiry):
    assert not is_in_scope(make_inquiry(services=[], description="Please build me a website for my company"))


def test_manufacturing_request_out_of_scope(make_inquiry):
    assert not is_in_scope(make_inquiry(services=[], description="We need manufacturing of 500 steel brackets"))


def test_gibberish_out_of_scope(make_inquiry):
    assert not is_in_scope(make_inquiry(services=[], description="asdf qwer zxcv lorem ipsum"))


def test_free_text_engineering_request_in_scope(make_inquiry):
    assert is_in_scope(make_inquiry(services=[], description="Stresses in a welded steel frame need a calculation"))


def test_ticked_service_wins_over_oos_words(make_inquiry):
    assert is_in_scope(make_inquiry(description="Also a website and app about production of this part"))


@pytest.mark.parametrize("text", [
    "Fatigue lifetime of a drive shaft under alternating load",
    "Eigenfrequency analysis of a fan housing at operating speed",
    "application stress analysis of a bracket",
])
def test_free_text_keywords_in_scope(make_inquiry, text):
    assert is_in_scope(make_inquiry(services=[], description=text))


def test_pressure_vessel_without_design_pressure_still_missing_with_tick(make_inquiry):
    inq = make_inquiry(services=["PRESSURE_VESSEL"], standards=["EN13445"], design_temp_c=100,
                       inputs=["drawings_2d", "operating_conditions", "material_spec"])
    assert assess(inq).missing == ["design_pressure_bar"]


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

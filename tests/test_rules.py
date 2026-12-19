import pytest

from app.rules import is_in_scope, missing_inputs


def test_complete_fea_has_no_missing(make_inquiry):
    assert missing_inputs(make_inquiry()) == []


def test_fea_missing_load_cases(make_inquiry):
    inq = make_inquiry(inputs=["cad_model", "material_spec", "boundary_conditions"])
    assert missing_inputs(inq) == ["load_cases"]


def test_pressure_vessel_needs_standard(make_inquiry):
    inputs = ["drawings_2d", "operating_conditions", "material_spec"]
    inq = make_inquiry(services=["PRESSURE_VESSEL"], inputs=inputs)
    assert missing_inputs(inq) == ["pressure_standard"]
    inq = make_inquiry(services=["PRESSURE_VESSEL"], standards=["EN13445"], inputs=inputs)
    assert missing_inputs(inq) == []


def test_multi_service_partial_missing(make_inquiry):
    inq = make_inquiry(services=["FATIGUE", "MODAL"], inputs=["cad_model"])
    assert missing_inputs(inq) == ["load_cases", "material_spec", "boundary_conditions", "load_spectrum"]


def test_short_description_flagged(make_inquiry):
    assert missing_inputs(make_inquiry(description="Please check my bracket")) == ["project_description"]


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
    "Lebensdauerberechnung einer Antriebswelle unter Wechselbelastung",
    "Ermüdungsnachweis der Schweißnaht nach FKM Richtlinie",
    "Eigenfrequenzanalyse eines Lüftergehäuses bei Betriebsdrehzahl",
    "application stress analysis of a bracket",
])
def test_free_text_keywords_in_scope(make_inquiry, text):
    assert is_in_scope(make_inquiry(services=[], description=text))

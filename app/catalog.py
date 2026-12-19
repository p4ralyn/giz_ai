"""Domain catalogue: single source of truth for services, inputs, rates."""

INPUTS = {
    "cad_model": "3D CAD model",
    "drawings_2d": "2D drawings",
    "load_cases": "Load cases",
    "material_spec": "Material specification",
    "boundary_conditions": "Boundary conditions / supports",
    "operating_conditions": "Operating conditions (pressure / temperature)",
    "load_spectrum": "Load spectrum (cycle counts)",
    "sketch": "Rough sketch only",
    "existing_fea": "Existing FEA model",
}

SERVICES = {
    "FEA_STATIC": {
        "label": "Static strength FEA",
        "required": ["cad_model", "load_cases", "material_spec", "boundary_conditions"],
        "keywords": ["fea", "fem", "finite element", "stress", "strength", "static"],
    },
    "FATIGUE": {
        "label": "Fatigue / lifetime analysis (FKM)",
        "required": ["cad_model", "load_cases", "material_spec", "load_spectrum"],
        "keywords": ["fatigue", "lifetime", "fkm", "cycles", "service life", "remaining life"],
    },
    "STEEL_EC3": {
        "label": "Steel structure verification (Eurocode 3)",
        "required": ["drawings_2d", "load_cases", "material_spec", "boundary_conditions"],
        "keywords": ["steel", "eurocode", "ec3", "beam", "frame"],
    },
    "PRESSURE_VESSEL": {
        "label": "Pressure vessel calculation (EN 13445 / AD 2000 / ASME VIII)",
        "required": ["drawings_2d", "operating_conditions", "material_spec"],
        "keywords": ["pressure", "vessel", "en 13445", "ad 2000", "asme", "boiler"],
    },
    "MODAL": {
        "label": "Vibration / modal analysis",
        "required": ["cad_model", "material_spec", "boundary_conditions"],
        "keywords": ["modal", "vibration", "resonance", "frequency", "eigenfrequency"],
    },
    "THERMAL": {
        "label": "Thermal / heat-transfer analysis",
        "required": ["cad_model", "operating_conditions", "material_spec"],
        "keywords": ["thermal", "heat", "cooling", "temperature distribution", "temperature field"],
    },
}

STANDARDS = {
    "EC3": "Eurocode 3",
    "EN13445": "EN 13445",
    "AD2000": "AD 2000",
    "ASME_VIII": "ASME VIII",
    "FKM": "FKM Guideline",
    "DIN743": "DIN 743",
    "UNSURE": "Not sure",
}
PRESSURE_STANDARDS = {"EN13445", "AD2000", "ASME_VIII"}

DELIVERABLES = {
    "report": "Calculation report",
    "authority_verification": "Verification for authority / TÜV",
    "optimisation": "Optimisation recommendations",
}

_ALL = "all"
_STRUCT = ["FEA_STATIC", "FATIGUE", "STEEL_EC3"]


def _chips(*pairs):
    return [{"label": l, "value": v} for l, v in pairs]


# Single source for depth fields: label, pillar, input kind, where required, assumption template, quick-reply chips.
# "optional": True = asked but never blocks. Legacy input ticks that satisfy a field live in intake.LEGACY.
FIELDS = {
    "material_grade": {"label": "Material grade", "pillar": "material", "kind": "text", "services": _ALL,
                       "assume_text": "Material grade unconfirmed — engineer assumes S355J2 structural steel pending confirmation",
                       "quick_replies": _chips(("S355J2", "S355J2"), ("1.4571 stainless", "1.4571"))},
    "load_case_bucket": {"label": "Load cases", "pillar": "loads", "kind": "select", "services": _STRUCT,
                         "options": [{"code": "1_2", "label": "1–2 load cases"}, {"code": "3_5", "label": "3–5 load cases"},
                                     {"code": "6_plus", "label": "6 or more load cases"}],
                         "assume_text": "Number of load cases unconfirmed — engineer assumes 1–2 load cases pending confirmation",
                         "quick_replies": _chips(("1–2 load cases", "1_2"), ("3–5 load cases", "3_5"))},
    "load_summary": {"label": "Load summary", "pillar": "loads", "kind": "text", "services": _ALL, "optional": True,
                     "assume_text": "Loads not itemised — engineer derives loads from the project description"},
    "design_pressure_bar": {"label": "Design pressure", "pillar": "loads", "kind": "number", "unit": "bar",
                            "services": ["PRESSURE_VESSEL"],
                            "assume_text": "Design pressure unconfirmed — engineer proposes a design pressure and confirms it before the final offer",
                            "quick_replies": _chips(("10 bar", 10), ("16 bar", 16))},
    "design_temp_c": {"label": "Design temperature", "pillar": "loads", "kind": "number", "unit": "°C",
                      "services": ["PRESSURE_VESSEL", "THERMAL"],
                      "assume_text": "Design temperature unconfirmed — engineer proposes a design temperature and confirms it before the final offer",
                      "quick_replies": _chips(("20 °C", 20), ("100 °C", 100), ("200 °C", 200))},
    "fluid_medium": {"label": "Fluid / medium", "pillar": "loads", "kind": "text", "services": ["PRESSURE_VESSEL"], "optional": True,
                     "assume_text": "Medium unconfirmed — engineer assumes a non-hazardous, non-corrosive medium"},
    "corrosion_allowance_mm": {"label": "Corrosion allowance", "pillar": "loads", "kind": "number", "unit": "mm",
                               "services": ["PRESSURE_VESSEL"], "optional": True,
                               "assume_text": "Corrosion allowance unconfirmed — engineer assumes 1 mm"},
    "frequency_range_hz": {"label": "Frequency range of interest", "pillar": "loads", "kind": "text", "unit": "Hz",
                           "services": ["MODAL"],
                           "assume_text": "Frequency range unconfirmed — engineer assumes 0–500 Hz",
                           "quick_replies": _chips(("0–100 Hz", "0-100"), ("0–500 Hz", "0-500"))},
    "target_load_cycles": {"label": "Target load cycles", "pillar": "loads", "kind": "text", "services": ["FATIGUE"],
                           "assume_text": "Target load cycles unconfirmed — engineer assumes 10^7 cycles (endurance range)",
                           "quick_replies": _chips(("10^5 cycles", "1e5"), ("10^7 cycles", "1e7"))},
    "thermal_regime": {"label": "Thermal regime", "pillar": "loads", "kind": "select", "services": ["THERMAL"],
                       "options": [{"code": "steady", "label": "Steady state"}, {"code": "transient", "label": "Transient"}],
                       "assume_text": "Thermal regime unconfirmed — engineer assumes steady-state conditions",
                       "quick_replies": _chips(("Steady state", "steady"), ("Transient", "transient"))},
    "support_description": {"label": "Boundary conditions / supports", "pillar": "supports", "kind": "text",
                            "services": ["FEA_STATIC", "STEEL_EC3", "MODAL"],
                            "assume_text": "Supports unconfirmed — engineer proposes realistic supports and confirms them with the customer"},
    "nonlinear_contact": {"label": "Nonlinear contact", "pillar": "supports", "kind": "bool", "services": ["FEA_STATIC"],
                          "optional": True, "assume_text": "Nonlinear contact not specified — engineer assumes linear (bonded) behaviour"},
    "pressure_standard": {"label": "Applicable pressure vessel standard (EN 13445, AD 2000 or ASME VIII)", "pillar": "standards", "kind": "select",
                          "services": ["PRESSURE_VESSEL"],
                          "options": [{"code": "EN13445", "label": "EN 13445"}, {"code": "AD2000", "label": "AD 2000"},
                                      {"code": "ASME_VIII", "label": "ASME VIII"}],
                          "assume_text": "Pressure vessel standard unconfirmed — engineer assumes EN 13445"},
    "deliverable_level": {"label": "Deliverable level", "pillar": "deliverable", "kind": "select", "services": _ALL,
                          "options": [{"code": "feasibility", "label": "Feasibility estimate"},
                                      {"code": "standard", "label": "Standard calculation report"},
                                      {"code": "auditable", "label": "Auditable report for authority / TÜV"}],
                          "assume_text": "Deliverable level unconfirmed — engineer assumes a standard calculation report",
                          "quick_replies": _chips(("Feasibility estimate", "feasibility"), ("Standard report", "standard"),
                                                  ("Auditable report", "auditable"))},
}

EXTRA_MISSING = {
    "project_description": "More detailed project description",
}

from app.policy import RATES, SURCHARGE  # noqa: E402,F401  (re-export)
DESCRIPTION_MIN_DETAIL = 30

OUT_OF_SCOPE_KEYWORDS = [
    "website", "web site", "app", "software", "manufacturing", "production", "machining",
    "pcb", "electrical", "legal", "lawyer", "recruitment", "marketing", "certification body",
    "notified body",
]
ENGINEERING_KEYWORDS = [
    "fea", "fem", "stress", "strength", "fatigue", "eurocode", "steel", "pressure", "vessel",
    "vibration", "modal", "thermal", "heat", "temperature", "calculation", "analysis", "structural",
]


def label(code: str) -> str:
    for table in (FIELDS, INPUTS, EXTRA_MISSING, SERVICES, DELIVERABLES):
        if code in table:
            v = table[code]
            return v if isinstance(v, str) else v["label"]
    return code

"""Domain catalogue: single source of truth for services, inputs, rates."""

INPUTS = {
    "cad_model": "3D CAD model",
    "drawings_2d": "2D drawings",
    "load_cases": "Load cases",
    "material_spec": "Material specification",
    "boundary_conditions": "Boundary conditions / supports",
    "operating_conditions": "Operating conditions (pressure / temperature)",
    "load_spectrum": "Load spectrum (cycle counts)",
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
        "keywords": ["fatigue", "lifetime", "life", "fkm", "cycles"],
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
        "keywords": ["thermal", "heat", "temperature", "cooling"],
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

EXTRA_MISSING = {
    "pressure_standard": "Applicable pressure vessel standard (EN 13445, AD 2000 or ASME VIII)",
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
    "vibration", "modal", "thermal", "heat", "calculation", "analysis", "structural",
]


def label(code: str) -> str:
    for table in (INPUTS, EXTRA_MISSING, SERVICES, DELIVERABLES):
        if code in table:
            v = table[code]
            return v if isinstance(v, str) else v["label"]
    return code

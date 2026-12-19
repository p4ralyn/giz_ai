"""Domain catalogue: single source of truth for services, inputs, rates."""

INPUTS = {
    "cad_model": {"en": "3D CAD model", "de": "3D-CAD-Modell"},
    "drawings_2d": {"en": "2D drawings", "de": "2D-Zeichnungen"},
    "load_cases": {"en": "Load cases", "de": "Lastfälle"},
    "material_spec": {"en": "Material specification", "de": "Werkstoffangaben"},
    "boundary_conditions": {"en": "Boundary conditions / supports", "de": "Randbedingungen / Lagerung"},
    "operating_conditions": {"en": "Operating conditions (pressure / temperature)", "de": "Betriebsbedingungen (Druck / Temperatur)"},
    "load_spectrum": {"en": "Load spectrum (cycle counts)", "de": "Lastkollektiv (Lastspielzahlen)"},
}

SERVICES = {
    "FEA_STATIC": {
        "en": "Static strength FEA",
        "de": "Statische Festigkeitsberechnung (FEM)",
        "required": ["cad_model", "load_cases", "material_spec", "boundary_conditions"],
        "keywords": ["fea", "fem", "finite element", "stress", "strength", "static", "festigkeit", "spannung"],
    },
    "FATIGUE": {
        "en": "Fatigue / lifetime analysis (FKM)",
        "de": "Ermüdungs- / Lebensdauerberechnung (FKM)",
        "required": ["cad_model", "load_cases", "material_spec", "load_spectrum"],
        "keywords": ["fatigue", "lifetime", "life", "fkm", "cycles", "ermüdung", "lebensdauer", "dauerfestigkeit"],
    },
    "STEEL_EC3": {
        "en": "Steel structure verification (Eurocode 3)",
        "de": "Stahlbau-Nachweis (Eurocode 3)",
        "required": ["drawings_2d", "load_cases", "material_spec", "boundary_conditions"],
        "keywords": ["steel", "eurocode", "ec3", "beam", "frame", "stahlbau", "stahl", "statik", "träger"],
    },
    "PRESSURE_VESSEL": {
        "en": "Pressure vessel calculation (EN 13445 / AD 2000 / ASME VIII)",
        "de": "Druckbehälterberechnung (EN 13445 / AD 2000 / ASME VIII)",
        "required": ["drawings_2d", "operating_conditions", "material_spec"],
        "keywords": ["pressure", "vessel", "en 13445", "ad 2000", "asme", "boiler", "druckbehälter", "druck", "behälter"],
    },
    "MODAL": {
        "en": "Vibration / modal analysis",
        "de": "Schwingungs- / Modalanalyse",
        "required": ["cad_model", "material_spec", "boundary_conditions"],
        "keywords": ["modal", "vibration", "resonance", "frequency", "eigenfrequency", "schwingung", "eigenfrequenz", "resonanz"],
    },
    "THERMAL": {
        "en": "Thermal / heat-transfer analysis",
        "de": "Thermische Analyse / Wärmeübertragung",
        "required": ["cad_model", "operating_conditions", "material_spec"],
        "keywords": ["thermal", "heat", "temperature", "cooling", "wärme", "thermisch", "temperatur", "kühlung"],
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
    "report": {"en": "Calculation report", "de": "Berechnungsbericht"},
    "authority_verification": {"en": "Verification for authority / TÜV", "de": "Nachweis für Behörde / TÜV"},
    "optimisation": {"en": "Optimisation recommendations", "de": "Optimierungsempfehlungen"},
}

EXTRA_MISSING = {
    "pressure_standard": {"en": "Applicable pressure vessel standard (EN 13445, AD 2000 or ASME VIII)", "de": "Anzuwendende Druckbehälter-Norm (EN 13445, AD 2000 oder ASME VIII)"},
    "project_description": {"en": "More detailed project description", "de": "Ausführlichere Projektbeschreibung"},
}

RATES = {"senior_engineer": 120, "engineer": 95, "documentation": 75}
SURCHARGE = {"standard": 0.0, "express": 0.20, "urgent": 0.40}
DESCRIPTION_MIN_DETAIL = 30

OUT_OF_SCOPE_KEYWORDS = [
    "website", "web site", "app", "software", "manufacturing", "production", "machining",
    "pcb", "electrical", "legal", "lawyer", "recruitment", "marketing", "certification body",
    "notified body", "webseite", "fertigung", "produktion", "rechtlich", "anwalt", "personalvermittlung",
]
ENGINEERING_KEYWORDS = [
    "fea", "fem", "stress", "strength", "fatigue", "eurocode", "steel", "pressure", "vessel",
    "vibration", "modal", "thermal", "heat", "calculation", "analysis", "structural",
    "festigkeit", "berechnung", "statik", "schwingung", "wärme", "stahlbau", "druckbehälter",
]


def label(code: str, lang: str) -> str:
    for table in (INPUTS, EXTRA_MISSING, SERVICES):
        if code in table:
            return table[code][lang]
    return code

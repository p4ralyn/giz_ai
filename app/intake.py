"""Deterministic intake assessment: what is provided, assumed or missing, and how ready the inquiry is."""
from dataclasses import dataclass

from app import policy
from app.catalog import DESCRIPTION_MIN_DETAIL, FIELDS, PRESSURE_STANDARDS, SERVICES, label

# depth field -> legacy input tick that also satisfies it (old payloads keep working)
LEGACY = {"material_grade": "material_spec", "load_case_bucket": "load_cases",
          "support_description": "boundary_conditions", "target_load_cycles": "load_spectrum"}
GEOMETRY = {"cad_model", "drawings_2d", "sketch", "existing_fea"}
ORDER = ["cad_model", "drawings_2d", "operating_conditions", *FIELDS, "project_description"]
ASSUME_CHIP = "Not sure — engineer to propose"


@dataclass
class Intake:
    missing: list[str]
    missing_labels: list[str]
    assumptions: list[str]
    feedback: list[dict]
    readiness: str
    completion_pct: int
    two_phase: bool


def _provided(code: str, inq) -> bool:
    have = set(inq.inputs)
    if code in ("cad_model", "drawings_2d"):
        return bool(GEOMETRY & have)
    if code == "operating_conditions":
        return code in have
    if code == "pressure_standard":
        return bool(PRESSURE_STANDARDS & set(inq.standards))
    if code == "deliverable_level" and inq.deliverables:
        return True
    if code == "project_description":
        return len(inq.description.strip()) >= DESCRIPTION_MIN_DETAIL
    return getattr(inq, code) not in (None, "") or LEGACY.get(code) in have


def _needed(inq) -> set[str]:
    out = {"project_description"}
    svcs = inq.services
    geo = next((c for c in ("cad_model", "drawings_2d") if any(c in SERVICES[s]["required"] for s in svcs)), None)
    if geo:
        out.add(geo)
    if any("operating_conditions" in SERVICES[s]["required"] for s in svcs):
        out.add("operating_conditions")
    out |= {c for c, f in FIELDS.items() if not f.get("optional") and any(f["services"] == "all" or s in f["services"] for s in svcs)}
    return out


def assess(inq) -> Intake:
    """Works on InquiryIn or IntakeDraft."""
    needed = _needed(inq)
    have = set(inq.inputs)
    missing, assumptions, feedback, provided = [], [], [], 0
    for code in (c for c in ORDER if c in needed):
        f = FIELDS.get(code)
        if _provided(code, inq):
            provided += 1
        elif f and code in inq.assume:
            assumptions.append(f["assume_text"])
            feedback.append({"severity": "warning", "pillar": f["pillar"], "field": code,
                             "message": f"Assumed: {f['assume_text']}", "quick_replies": []})
        else:
            missing.append(code)
            chips = [{"label": q["label"], "field": code, "value": q["value"]} for q in (f or {}).get("quick_replies", [])]
            if f:
                chips.append({"label": ASSUME_CHIP, "field": code, "assume": True})
            feedback.append({"severity": "blocker", "pillar": f["pillar"] if f else "geometry", "field": code,
                             "message": f"Please provide: {label(code)}.", "quick_replies": chips})
    if not inq.services:
        feedback.append({"severity": "blocker", "pillar": "geometry", "field": "services",
                         "message": "Select at least one service.", "quick_replies": []})
    warned = bool(inq.services) and policy.needs_cad_rebuild(inq)
    if warned:
        feedback.append({"severity": "warning", "pillar": "geometry", "field": "cad_model", "quick_replies": [],
                         "message": "Only 2D drawings or a sketch were supplied: the 3D model must be rebuilt, which adds effort."})
    two_phase = "sketch" in have and "cad_model" not in have and policy.is_auditable(inq)
    if two_phase:
        feedback.append({"severity": "warning", "pillar": "deliverable", "field": "deliverable_level", "quick_replies": [],
                         "message": "A sketch cannot support an auditable deliverable: we suggest two phases (feasibility first, verification once geometry is confirmed)."})
    if not inq.services or missing:
        readiness = "INCOMPLETE"
    elif assumptions or warned or two_phase:
        readiness = "BUDGETARY_READY"
    else:
        readiness = "FIXED_QUOTE_READY"
    pct = round(100 * (provided + 0.5 * len(assumptions)) / len(needed)) if inq.services else 0
    return Intake(missing, [label(c) for c in missing], assumptions, feedback, readiness, pct, two_phase)

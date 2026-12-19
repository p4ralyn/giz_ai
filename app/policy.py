"""Single source of pricing policy: numbers, arithmetic and the prompt's rules text."""
import json

RATES = {"senior_engineer": 120, "engineer": 95, "documentation": 75}
SURCHARGE = {"standard": 0.0, "express": 0.20, "urgent": 0.40}
TOL = 0.01
LINE_HOURS = (0.5, 80.0)
BAND = (0.7, 1.3)


def amount(role: str, hours: float) -> float:
    return round(hours * RATES[role], 2)


def totals(amounts: list[float], urgency: str) -> tuple[float, float, float]:
    sub = round(sum(amounts), 2)
    pct = SURCHARGE[urgency]
    return sub, pct, round(sub * (1 + pct), 2)


def hours_band(services: list[str], retrieved: list[dict]) -> tuple[float, float] | None:
    bands = []
    for s in services:
        sums = [
            sum(li["hours"] for li in q["line_items"] if li["service"] == s)
            for q in retrieved
            if any(li["service"] == s for li in q["line_items"])
        ]
        if sums:
            bands.append((min(sums), max(sums)))
    if not bands:
        return None
    return BAND[0] * sum(b[0] for b in bands), BAND[1] * sum(b[1] for b in bands)


def prompt_rules(urgency: str) -> str:
    lo, hi = LINE_HOURS
    return (
        f'Rate card (EUR/h): {json.dumps(RATES)}. Urgency "{urgency}" surcharge: {SURCHARGE[urgency]} (urgency_surcharge_pct). currency must be "EUR".\n'
        "- Use the card rate for each role; amount = hours x rate; subtotal = sum of amounts; total = subtotal x (1 + surcharge); "
        f"arithmetic must be exact to within {TOL}.\n"
        f"- Each line {lo:g}-{hi:g} hours; total hours must stay within {BAND[0]:.0%}-{BAND[1]:.0%} of the precedents' range "
        "(per requested service, the min and max of that service's hours across the retrieved quotes, summed).\n"
        "- Do NOT add line items for CAD reconstruction, extra load cases, nonlinear contact or auditable documentation, and never cite POLICY: "
        "the system adds those lines itself. Do not mention these adjustments in assumptions either."
    )


def is_auditable(inq) -> bool:
    return inq.deliverable_level == "auditable" or "authority_verification" in inq.deliverables


def needs_cad_rebuild(inq) -> bool:
    have = set(inq.inputs)
    if have & {"cad_model", "existing_fea"}:
        return False
    # sketch always needs a rebuild; 2D drawings only when a requested service needs a 3D model
    from app.catalog import SERVICES  # local: catalog re-exports policy, avoid an import cycle
    return "sketch" in have or ("drawings_2d" in have and any("cad_model" in SERVICES[s]["required"] for s in inq.services))


def adjustments(inq, intake=None) -> list[dict]:
    """Fixed, explicit effort lines the code (not the model) adds. intake reserved for future rules."""
    if not inq.services:
        return []

    def svc(*prefs):
        return next((s for s in inq.services if s in prefs), inq.services[0])

    rows = []
    if needs_cad_rebuild(inq):
        rows.append(("3D CAD reconstruction from 2D drawings / sketch", svc(), "engineer", 6))
    if inq.load_case_bucket in ("3_5", "6_plus"):
        rows.append(("Additional load cases", svc("FEA_STATIC", "STEEL_EC3", "FATIGUE"), "engineer", 8 if inq.load_case_bucket == "3_5" else 20))
    if inq.nonlinear_contact:
        rows.append(("Nonlinear contact modelling", svc("FEA_STATIC"), "senior_engineer", 10))
    if is_auditable(inq):
        rows.append(("Auditable documentation", svc(), "documentation", 8))
        rows.append(("Verification review for authority submission", svc(), "senior_engineer", 4))
    return [
        {"task": t, "service": s, "role": r, "hours": h, "rate": RATES[r], "amount": amount(r, h), "source_quote_ids": ["POLICY"]}
        for t, s, r, h in rows
    ]

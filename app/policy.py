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
        "(per requested service, the min and max of that service's hours across the retrieved quotes, summed)."
    )

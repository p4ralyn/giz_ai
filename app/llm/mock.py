"""Deterministic offline drafter. Always passes the validator."""
from app.catalog import RATES, SURCHARGE, label
from app.models import DraftContext

_FEEDBACK = {
    "en": {
        "hi": "Dear {name},\n\nThank you for your inquiry.",
        "need": " To prepare an offer we still need the following information:\n{items}\n",
        "next": " One of our engineers will review your request and send you an offer.",
    },
    "de": {
        "hi": "Guten Tag {name},\n\nvielen Dank für Ihre Anfrage.",
        "need": " Für die Angebotserstellung benötigen wir noch folgende Angaben:\n{items}\n",
        "next": " Ein Ingenieur prüft Ihre Anfrage und sendet Ihnen ein Angebot.",
    },
}


class MockClient:
    name = "mock"

    def generate_draft(self, ctx: DraftContext) -> dict:
        inq = ctx.inquiry
        items, cited = [], []
        for s in inq.services:
            q = next((q for q in ctx.retrieved if s in q["services"]), None)
            if q is None:
                continue
            cited.append(q["id"])
            for li in q["line_items"]:
                if li["service"] != s:
                    continue
                rate = RATES[li["role"]]
                items.append({
                    "task": li["task"], "service": s, "role": li["role"],
                    "hours": li["hours"], "rate": rate,
                    "amount": round(li["hours"] * rate, 2), "source_quote_ids": [q["id"]],
                })
        sub = round(sum(i["amount"] for i in items), 2)
        pct = SURCHARGE[inq.urgency]
        t = _FEEDBACK[inq.language]
        feedback = t["hi"].format(name=inq.name)
        if ctx.missing:
            feedback += t["need"].format(items="\n".join(f"- {label(c, inq.language)}" for c in ctx.missing))
        feedback += t["next"]
        summary = (
            f"Customer requests: {', '.join(label(s, 'en') for s in inq.services)}. "
            f"Urgency is {inq.urgency}. "
            f"Inputs provided: {', '.join(inq.inputs) or 'none'}. Inputs missing: {', '.join(ctx.missing) or 'none'}. "
            f"Draft hours are copied from similar past quotes: {', '.join(dict.fromkeys(cited)) or 'none'}. "
            "Engineer must review hours before any offer is sent."
        )
        return {
            "internal_summary": summary,
            "customer_feedback": feedback,
            "quote": {
                "line_items": items, "subtotal": sub, "urgency_surcharge_pct": pct,
                "total": round(sub * (1 + pct), 2), "currency": "EUR",
                "assumptions": ["Customer inputs are complete and accurate", "One review round included", "Standard tools and methods apply"],
                "exclusions": ["Physical testing", "Manufacturing drawings", "Third-party certification fees"],
            },
            "checklist": [
                {"step": "Confirm received inputs with customer", "role": "engineer"},
                {"step": "Set up calculation model", "role": "engineer"},
                {"step": "Run analysis", "role": "engineer"},
                {"step": "Engineer review of results", "role": "senior_engineer"},
                {"step": "Write calculation report", "role": "documentation"},
            ],
        }

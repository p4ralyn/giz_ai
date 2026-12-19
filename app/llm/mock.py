"""Deterministic offline drafter. Always passes the validator."""
from app import policy
from app.catalog import label
from app.intake import assess
from app.models import DraftContext

_HI = "Dear {name},\n\nThank you for your inquiry."
_NEED = " To prepare an offer we still need the following information:\n{items}\n"
_NEXT = " One of our engineers will review your request and send you an offer."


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
                items.append({
                    "task": li["task"], "service": s, "role": li["role"],
                    "hours": li["hours"], "rate": policy.RATES[li["role"]],
                    "amount": policy.amount(li["role"], li["hours"]), "source_quote_ids": [q["id"]],
                })
        sub, pct, total = policy.totals([i["amount"] for i in items], inq.urgency)
        feedback = _HI.format(name=inq.name)
        if ctx.missing:
            feedback += _NEED.format(items="\n".join(f"- {label(c)}" for c in ctx.missing))
        feedback += _NEXT
        summary = (
            f"Customer requests: {', '.join(label(s) for s in inq.services)}. "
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
                "total": total, "currency": "EUR",
                "assumptions": ["Customer inputs are complete and accurate", "One review round included", "Standard tools and methods apply", *assess(inq).assumptions],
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

    def extract_json(self, prompt, schema, file_bytes=None, mime=None):
        return None  # offline: callers fall back to rule-based extraction

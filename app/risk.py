"""Under-quote risk hints from historical overruns (internal only)."""
THRESHOLD = 0.15


def flags(retrieved: list[dict]) -> list[str]:
    over = {}
    for q in retrieved:
        lines = q["line_items"]
        if lines and all(li.get("actual_hours") is not None for li in lines):
            over[q["id"]] = sum(li["actual_hours"] for li in lines) / sum(li["hours"] for li in lines) - 1
    if not over or sum(over.values()) / len(over) <= THRESHOLD:
        return []
    ids = ", ".join(i for i, o in over.items() if o > 0)
    return [f"Similar past jobs overran quoted hours by {sum(over.values()) / len(over):.0%} on average ({ids}) — consider a contingency"]

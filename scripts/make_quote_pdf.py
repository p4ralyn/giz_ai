"""Generate data/samples/legacy_quote.pdf (synthetic, anonymised) via Playwright. Run: uv run python scripts/make_quote_pdf.py"""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROWS = [("Model preparation and meshing", "FEA_STATIC", "engineer", 11, 95), ("Static load case analysis", "FEA_STATIC", "engineer", 15, 95),
        ("Review of results", "FEA_STATIC", "senior_engineer", 5, 120), ("Report", "FEA_STATIC", "documentation", 6, 75)]
TOTAL = sum(h * r for *_, h, r in ROWS)  # standard urgency: no surcharge
HTML = f"""<html><body style="font-family:sans-serif;margin:40px">
<h1>Quote HQ-2024-110</h1>
<p>Client sector: rail components supplier. Outcome: won. Duration: 3 weeks. Urgency: standard. Standards: none.</p>
<h2>Static strength check of a bogie bracket</h2>
<p>Linear static strength verification of a welded steel bracket under two service load cases, with weld check.</p>
<p>Services: FEA_STATIC</p>
<table border="1" cellpadding="6" style="border-collapse:collapse">
<tr><th>Task</th><th>Service</th><th>Role</th><th>Hours</th><th>Rate EUR/h</th><th>Actual hours</th></tr>
{''.join(f'<tr><td>{t}</td><td>{s}</td><td>{r}</td><td>{h}</td><td>{rt}</td><td>{h + 1}</td></tr>' for t, s, r, h, rt in ROWS)}
</table>
<p><b>Total: EUR {TOTAL:.2f}</b></p>
<p>Lessons: Support stiffness had to be clarified after kickoff.</p>
</body></html>"""

if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.set_content(HTML)
        page.pdf(path=str(Path(__file__).parent.parent / "data" / "samples" / "legacy_quote.pdf"))
        b.close()

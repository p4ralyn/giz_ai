"""Render two synthetic English drawings (PNG + PDF) to data/samples/. Run: uv run python scripts/make_samples.py"""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent.parent / "data" / "samples"

PAGE = """<html><body style="margin:0;background:#fff;font-family:Arial,sans-serif">
<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="780" viewBox="0 0 1100 780">
<rect x="10" y="10" width="1080" height="760" fill="none" stroke="#000" stroke-width="2"/>
{shape}
<g stroke="#000" fill="none"><rect x="640" y="590" width="440" height="170"/>
<path d="M640 625H1080M640 660H1080M640 695H1080M640 730H1080M860 590V760"/></g>
<g font-size="14" fill="#000">{title}</g>
{extra}
</svg></body></html>"""


def rows(items):
    """Title block rows: one 'Label: value' per line, bottom-right of the sheet."""
    return "".join(f'<text x="650" y="{612 + 35 * i}">{t}</text>' for i, t in enumerate(items))


BRACKET = PAGE.format(
    shape='<g stroke="#000" stroke-width="3" fill="#eee"><path d="M150 200H500V260H230V520H150Z"/></g>'
          '<g stroke="#000" fill="none"><circle cx="190" cy="460" r="14"/><circle cx="190" cy="270" r="14"/></g>'
          '<g font-size="14"><text x="260" y="180">350</text><text x="100" y="360">320</text>'
          '<text x="180" y="560">2x dia 18 H7</text><text x="300" y="300">Weld a4 all around</text></g>',
    title=rows(["Mounting bracket BR-001", "Material: S355J2", "Thickness: 12 mm", "Weight: 4.8 kg",
                "Tolerance: ISO 2768-mK"]),
    extra="")

VESSEL = PAGE.format(
    shape='<g stroke="#000" stroke-width="3" fill="#eee"><rect x="200" y="200" width="300" height="360" rx="60"/></g>'
          '<g font-size="14"><text x="230" y="150">Dia 800 x 1200 long</text></g>',
    title=rows(["Pressure vessel V-12 (PV-002)", "Material: 1.4571", "Wall thickness: 6 mm", "Weight: 210 kg",
                "Tolerance: ISO 2768-mK"]),
    extra='<g font-size="15"><text x="560" y="140" font-weight="bold">Design data</text>'
          '<text x="560" y="170">Design pressure: 11 bar</text><text x="560" y="200">Design temperature: 120 °C</text>'
          '<text x="560" y="230">Medium: process water</text></g>')

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1100, "height": 780})
        pg.set_content(BRACKET)
        pg.screenshot(path=OUT / "drawing_bracket.png")
        pg.set_content(VESSEL)
        pg.pdf(path=OUT / "drawing_vessel.pdf", width="1100px", height="780px", print_background=True)
        b.close()

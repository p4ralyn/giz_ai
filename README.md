# Engineering Inquiry Web Tool & Quote Agent

GIZ AI Innovation Challenge 2027, Challenge VIII. Author: Pragun Kathuria.

An engineering-services SME embeds an inquiry form on its homepage. An AI agent turns each inquiry into an internal summary, a readiness assessment with feedback for the customer, and a draft quote with an engineer checklist. Code decides scope, missing and assumed inputs, readiness, adjustment lines and arithmetic; the LLM (Gemini) only writes and reads text and drawings; a rule-based validator checks every draft; an engineer approves. No LLM key needed: a deterministic mock runs offline.

## Features

- **Six-pillar engineering intake** (geometry, material, loads, supports, design standards, deliverable level), with fields that depend on the selected services.
- **Assumptions and readiness:** "Not sure - engineer to propose" per field; readiness Incomplete / Budgetary / Fixed-quote ready with a live meter and quick-reply chips.
- **Policy adjustment lines** added by code (3D CAD rebuild, extra load cases, nonlinear contact, auditable documentation) and a two-phase offer for sketch-only inquiries.
- **Multimodal intake:** paste an email to auto-fill the form (Gemini, or a rule-based parser offline); upload a 2D drawing (PDF/PNG/JPG) and Gemini reads the title block. Auto-filled fields carry "from your text / drawing" badges.
- **Customer advisor:** anonymised "also consider" suggestions from past quotes with "+ Add to scope".
- **Historical quote import** (JSON / CSV / PDF) with quoted vs actual hours and internal under-quote risk flags on the review page.
- **Review page** with validator report, fallback reason and a printable quote template.
- **Guardrails:** validated, grounded drafts, offline mock fallback, per-bucket rate limits, size caps, admin throttle.

## Quick start

```bash
uv sync
uv run playwright install chromium   # only needed for the browser E2E tests
uv run uvicorn --factory app.main:create_app --reload
```

Open http://127.0.0.1:8000/demo (customer form) and http://127.0.0.1:8000/review (engineer view; enter the `ADMIN_TOKEN`, or the token printed at startup if unset).

Behind a reverse proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>` so per-IP rate limits see real clients.

## Docker

```bash
docker build -t giz-inquiry .
docker run -p 8000:8000 -e LLM_MODE=mock -e ADMIN_TOKEN=change-me giz-inquiry
```

Pass `GEMINI_API_KEY` as an env var at run time; it is never baked into the image.

## Live Gemini

```bash
cp .env.example .env     # set GEMINI_API_KEY, keep LLM_MODE=auto
```

`LLM_MODE`: `auto` (Gemini if a key is set, else mock), `gemini`, `mock`. Other variables are documented in `.env.example`.

## Tests

```bash
uv run pytest -q                  # all 106 tests, offline
uv run pytest -q -m "not e2e"     # without browser tests
```

## Samples and quote import

`data/samples/` holds demo inputs: `drawing_bracket.png` and `drawing_vessel.pdf` (upload in the widget; needs the live model), and `quotes_export.json`, `quotes_export.csv` and `legacy_quote.pdf` for the admin quote import. Import needs the admin token (header `X-Admin-Token`); PDF content is base64 and needs `GEMINI_API_KEY`:

```bash
TOKEN=<your ADMIN_TOKEN>
curl -s -X POST http://127.0.0.1:8000/api/admin/quotes/import \
  -H "X-Admin-Token: $TOKEN" -H "Content-Type: application/json" \
  -d "{\"format\":\"pdf\",\"content\":\"$(base64 -i data/samples/legacy_quote.pdf | tr -d '\n')\"}"
# JSON or CSV (no key needed): content is the file text
python3 -c "import json;print(json.dumps({'format':'csv','content':open('data/samples/quotes_export.csv').read()}))" \
  | curl -s -X POST http://127.0.0.1:8000/api/admin/quotes/import -H "X-Admin-Token: $TOKEN" -H "Content-Type: application/json" -d @-
```

The reply is `{imported, replaced, errors}`. The interactive `/docs` page also works: enter the token in the `X-Admin-Token` field.

## Embed on a homepage

```html
<script src="https://HOST/widget.js" defer></script>
<inquiry-widget api-base="https://HOST"></inquiry-widget>
<!-- or -->
<iframe src="https://HOST/embed" title="Inquiry" width="100%" height="900" style="border:0"></iframe>
```

Set `CORS_ORIGINS` to the homepage origin. If the homepage uses a CSP, allow `script-src` and `connect-src` for HOST.

## Layout

See [ARCHITECTURE.md](ARCHITECTURE.md) for modules, request flow, API and guardrails. Code is in `app/`, tests in `tests/`, seed data in `data/historical_quotes.json`.

## Data

All data is synthetic: 15 invented, anonymised historical quotes and a fictional demo company. No real customer or company data.

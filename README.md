# Engineering Inquiry Web Tool & Quote Agent

GIZ AI Innovation Challenge 2027, Challenge VIII. Author: Pragun Kathuria.

An engineering-services SME embeds an inquiry form on its homepage. An AI agent turns each inquiry into an internal summary, a list of missing inputs for the customer, and a draft quote with an engineer checklist. Code decides scope, missing inputs and arithmetic; the LLM (Gemini) only writes; a rule-based validator checks every draft; an engineer approves. No LLM key needed: a deterministic mock runs offline.

## Quick start

```bash
uv sync
uv run playwright install chromium   # only needed for the browser E2E tests
uv run uvicorn --factory app.main:create_app --reload
```

Open http://127.0.0.1:8000/demo (customer form) and http://127.0.0.1:8000/review (engineer view; enter the `ADMIN_TOKEN`, or the token printed at startup if unset).

Behind a reverse proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>` so per-IP rate limits see real clients.

## Live Gemini

```bash
cp .env.example .env     # set GEMINI_API_KEY, keep LLM_MODE=auto
```

`LLM_MODE`: `auto` (Gemini if a key is set, else mock), `gemini`, `mock`. Other variables are documented in `.env.example`.

## Tests

```bash
uv run pytest -q                  # all 116 tests, offline
uv run pytest -q -m "not e2e"     # without browser tests
```

## Embed on a homepage

```html
<script src="https://HOST/widget.js" defer></script>
<inquiry-widget api-base="https://HOST" lang="en"></inquiry-widget>
<!-- or -->
<iframe src="https://HOST/embed" title="Inquiry" width="100%" height="900" style="border:0"></iframe>
```

Set `CORS_ORIGINS` to the homepage origin. If the homepage uses a CSP, allow `script-src` and `connect-src` for HOST.

## Layout

See [ARCHITECTURE.md](ARCHITECTURE.md) for modules, request flow, API and guardrails. Code is in `app/`, tests in `tests/`, seed data in `data/historical_quotes.json`.

## Data

All data is synthetic: 15 invented, anonymised historical quotes and a fictional demo company. No real customer or company data.

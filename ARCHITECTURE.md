# Architecture

Engineering Inquiry Web Tool & Quote Agent. An SME puts an inquiry form on its homepage. An AI agent turns each inquiry into an internal summary, a list of missing inputs to send back to the customer, and a draft quote with a task checklist. The quote is based on the SME's past quotes, and a rule-based validator checks it before anyone sees it.

> This file describes the codebase as it is **now**. Sections are updated in place whenever something changes.

## 1. Overview

Status: feature-complete prototype. Embeddable widget → FastAPI → rules + retrieval + LLM draft + validator → SQLite, with an engineer review page. 116 tests (unit, API, browser E2E).

Core principle: **the code decides and the LLM only writes**. Code decides scope, missing inputs and arithmetic. The LLM (Google Gemini) writes the summary, the customer feedback and the draft quote. A deterministic validator checks every draft. If the model is unavailable or keeps failing validation, a mock generator with no LLM takes over.

## 2. Repository layout

| Path | Purpose |
|---|---|
| `ARCHITECTURE.md` | This document |
| `README.md` | Quick start, embedding, tests |
| `scripts/` | `make_submission.sh` (builds the submission ZIP), `screenshots.py` |
| `pyproject.toml`, `uv.lock` | uv project (`requires-python >= 3.12`), pinned deps |
| `.env.example` | Every environment variable with safe defaults |
| `app/config.py` | `Settings` (frozen dataclass) + `load_settings()` from env |
| `app/catalog.py` | Single source of truth for the domain: services, inputs, standards, deliverables, rates, surcharges, keyword lists, EN/DE labels |
| `app/models.py` | Pydantic models: `InquiryIn`, `AgentDraft` (`Quote`, `LineItem`, `ChecklistItem`), `InquiryResponse`; `DraftContext` dataclass |
| `app/db.py` | SQLite access: schema, seeding from JSON, inquiry save/get/list |
| `app/retrieval.py` | TF-IDF retrieval of similar historical quotes |
| `app/policy.py` | Quote policy: rate card, surcharges, tolerance, line-hour bounds, hours band, line and total arithmetic, and the prompt's pricing-rules text |
| `app/rules.py` | Deterministic scope gate and missing-input check |
| `app/validator.py` | Deterministic validator for AI-drafted quotes (9 rules) |
| `app/agent.py` | Pipeline orchestration: scope → service inference → missing inputs → retrieval → LLM draft → validate → retry → fallback |
| `app/llm/mock.py` | `MockClient`: deterministic draft built from precedents (offline fallback) |
| `app/llm/gemini.py` | `GeminiClient` + `build_prompt`: Gemini structured-JSON drafting |
| `app/main.py` | FastAPI app factory `create_app()`: routes, guardrails, static pages |
| `app/static/widget.js` | `<inquiry-widget>` Web Component (Shadow DOM, EN/DE): the embeddable form |
| `app/static/embed.html` | Widget-only page for `<iframe>` embedding |
| `app/static/demo.html` | Fictional SME homepage showing the one-line embed |
| `app/static/review.html` | Engineer review page (admin token): summary, draft quote, checklist, validator report |
| `tests/e2e/` | Playwright browser tests against a live uvicorn server |
| `data/historical_quotes.json` | 15 synthetic, anonymised historical quotes (seed data) |
| `tests/` | pytest suite; `conftest.py` provides `make_inquiry()` factory |

## 3. Request flow

`run_pipeline(inq, quotes, client)` in `app/agent.py`:
HTTP: the widget sends `POST /api/inquiries` with the `InquiryIn` JSON. `app/main.py` then checks, in order: size guard, honeypot, rate limit, `run_pipeline`, save to SQLite, then the reply. The reply holds only `{inquiry_id, status, customer_message, missing_inputs (labels)}`, never a quote or price. Engineers read the full result through the admin endpoints on `/review`.

Pipeline:

1. **Scope gate.** `is_in_scope`. For free text, the check uses the engineering keywords plus every service's keywords, in EN and DE. If out of scope, stop with status `out_of_scope` and no draft.
2. **Service inference.** For free-text requests with no ticked services, infer services from the catalogue keywords, or else take the top retrieved quote's services. An effective inquiry copy is used from here on.
3. **Missing inputs.** `missing_inputs(eff)` gives a list of codes.
4. **Retrieval.** `retrieve(eff, quotes)` gives the precedents.
5. **Draft and validate.** The client drafts and `validate()` checks it. If there are violations, the client gets one retry with the violations fed back, each naming the exact label it must quote.
6. **Fallback.** The mock client is never retried, because its output is deterministic. If the retry still fails, `MockClient` drafts instead, with `fallback_used=True` and a short `fallback_reason`. A client exception (network, timeout, 429/503, malformed JSON) skips the retry and goes straight to the mock, so the customer is never left waiting. If even the mock draft fails validation (for example, no matching past quote), `fallback_reason` tells the engineer to prepare the quote by hand.
7. **Result.** `PipelineResult` holds status (`needs_info` if inputs are missing, else `ready_for_review`), missing codes, retrieved ids, draft, final violations, llm_mode, fallback flag and reason, attempts, and effective services.

The result builds its own customer-facing output. `customer_message` holds the EN/DE decline for out-of-scope requests and the draft's `customer_feedback` otherwise. `missing_labels` holds the missing inputs as labels in the inquiry language. `record()` returns the JSON that gets stored. `thanks_message(lang)` gives the honeypot reply. `PipelineResult` takes keyword arguments only.

## 4. Components

**Quote policy (`app/policy.py`).** One module owns every pricing number and the arithmetic:
- `RATES` and `SURCHARGE`
- `TOL` (0.01), `LINE_HOURS` (0.5–80) and `BAND` (0.7–1.3)
- `amount(role, hours)` and `totals(amounts, urgency)`
- `hours_band(services, retrieved)`
- `prompt_rules(urgency)`, the pricing-rules text inserted into the Gemini prompt, including the exact 70–130 % hours band

The validator, the mock and the prompt all read from this module, so the model is told exactly the rules it is checked against. `catalog.py` re-exports `RATES` and `SURCHARGE`.

**Catalogue (`app/catalog.py`).** Six services: `FEA_STATIC`, `FATIGUE`, `STEEL_EC3`, `PRESSURE_VESSEL`, `MODAL`, `THERMAL`. Each one lists its required inputs, out of seven input types (CAD model, 2D drawings, load cases, material spec, boundary conditions, operating conditions, load spectrum). `label(code, lang)` returns EN/DE labels for inputs, services and the extra missing items (`pressure_standard`, `project_description`).

**Models (`app/models.py`).** `InquiryIn` is the form payload. It strips whitespace (so a blank name fails), checks the email by regex, requires consent to be true, rejects unknown codes and de-duplicates lists. `website` is a honeypot field. The code `Literal` types are built from the catalogue keys, and a test guards against drift between the two. `AgentDraft` is the JSON contract the LLM must return. It is also passed to Gemini as the response schema.

**API (`app/main.py`).** `create_app(settings=None, client=None)` opens one SQLite connection, loads the quotes once, and picks the LLM client once at startup.

| Route | Access | Purpose |
|---|---|---|
| `POST /api/inquiries` | public | submit an inquiry |
| `GET /api/catalog` | public | services, inputs, standards, deliverables and urgency, with EN/DE labels |
| `GET /api/health` | public | status and `llm_mode` |
| `GET /api/inquiries` | admin (`X-Admin-Token`) | list inquiries |
| `GET /api/inquiries/{id}` | admin | full result for one inquiry |
| `GET /api/historical-quotes` | admin | the 15 seed quotes |
| `/widget.js`, `/embed`, `/demo`, `/review` | static | widget and pages; `/` redirects to `/demo` |

**Widget (`app/static/widget.js`).** A custom element `<inquiry-widget api-base="" lang="en">` in a Shadow DOM, so the host site's CSS can't break it and its CSS can't leak out. It loads `/api/catalog`, renders every form field, and toggles between EN and DE while keeping the entered values. It shows field errors for 422 responses and a retry message for 429. Results appear in a `role=status` box that takes focus. The widget never shows prices. All DOM text is set with `textContent`, so there is no innerHTML XSS.

**Embedding on the SME homepage.** Either `<script src="https://HOST/widget.js" defer></script><inquiry-widget api-base="https://HOST"></inquiry-widget>`, or `<iframe src="https://HOST/embed">`. Allowed origins come from `CORS_ORIGINS`. No `X-Frame-Options` header is set, so the iframe embed keeps working.

**Review page (`app/static/review.html`).** Lists inquiries with status, the effective (inferred) services, LLM mode and the fallback flag. Each detail view shows:
- the internal summary
- missing inputs
- retrieved precedents
- the draft quote table, labelled "DRAFT — requires engineer approval"
- assumptions and exclusions
- the checklist
- the validator result
- the fallback reason
- the exact message sent to the customer, which is stored with the result (including decline texts)

**Rules (`app/rules.py`).** `is_in_scope(inq)` returns true when any service is ticked. Otherwise the description must contain an engineering keyword and no out-of-scope keyword. The engineering check uses `ENGINEERING_KEYWORDS` plus all service keywords, so German free text such as "Lebensdauerberechnung…" is in scope. Matching is whole-word for keywords of 3 characters or fewer and word-prefix for longer ones, in EN and DE. `missing_inputs(inq)` returns codes in catalogue order: required inputs not ticked, then `pressure_standard` (pressure vessel without EN 13445 / AD 2000 / ASME VIII), then `project_description` (under 30 characters).

**LLM clients (`app/llm/`).** Both clients expose `name` and `generate_draft(ctx: DraftContext) -> dict`.
- **`MockClient`.** For each service it copies line items from the first retrieved quote containing that service, at card rates, citing that quote, with the urgency surcharge applied. It writes the summary and the EN/DE feedback (missing labels verbatim, never money) from templates.
- **`GeminiClient`.** Calls `google-genai` `generate_content` with `response_mime_type=application/json` and `response_json_schema=AgentDraft`, with a 30 s timeout. The prompt contains the role, language rules, the rate card (for line items only), the retrieved quotes without amounts, the citation and coverage rules, the validator rules in plain words, the missing labels, and previous violations. Customer text goes inside an escaped `<customer_inquiry>` data block. The prompt also says to greet the customer by full name without guessing gender or adding titles, and not to claim that files were reviewed. `get_client(settings)` selects mock, gemini or auto (Gemini if `GEMINI_API_KEY` is set).

**Retrieval (`app/retrieval.py`).** `retrieve(inq, quotes, k=3)` first takes the best-matching quote for each requested service, so every service has a precedent. It then fills up to `max(k, len(services))` by TF-IDF cosine over title, description, services and standards, with ties broken by quote id.

**Validator (`app/validator.py`).** `validate(draft, inq, retrieved, missing) -> list[str]` returns tagged violations; an empty list means valid. Rules:
1. Schema
2. Rate card
3. Arithmetic, surcharge and currency
4. Every line cites a retrieved quote
5. Exact service coverage
6. Hours plausibility: 0.5–80 h per line, and the total within [0.7×min, 1.3×max] of the retrieved precedents per service
7. The checklist contains a review step
8. Customer text is non-empty, has no price, currency or HQ- id, and names every missing input. Bare numbers are deliberately not flagged, because labels such as "AD 2000" must appear.
9. No email or phone in the internal summary. ISO dates are not treated as phone numbers.

## 5. Data

SQLite (`DB_PATH`, `:memory:` in tests). Table `historical_quotes(id, data JSON)` is seeded from `data/historical_quotes.json` when empty. Table `inquiries(id, created_at, payload JSON, status, result JSON, llm_mode, fallback_used)` stores each submission with its full pipeline result. The 15 quotes (`HQ-2025-001`…`015`) cover all six services, at least twice each, and include 3 multi-service jobs. Sectors are anonymised, every line item is tagged with a service and role, and `total_eur = Σ hours×rate × (1+surcharge)`.

## 6. Guardrails

| Layer | Guardrail |
|---|---|
| Input | Pydantic `InquiryIn`: types and lengths (email ≤254 characters), known codes only, email regex, strict-boolean consent required; NaN and infinity rejected in quote numbers |
| Abuse | Per-IP rate limit (429) applied before the honeypot check, so bots are throttled too; honeypot field (silent 200, nothing stored); 20 KB body cap enforced on both Content-Length and streamed bytes (413) |
| Decisions | Scope and missing inputs decided by deterministic rules, never by the LLM |
| Grounding | Retrieval of precedents; every quote line must cite a retrieved quote |
| Output | 9-rule validator (arithmetic, rate card, citations, coverage, hours band, review step, no price or ID leak to the customer, no PII in the summary) |
| Robustness | Gemini concurrency and daily-call caps (past them, requests fall back to the mock); one retry with violations fed back, then deterministic mock fallback; a pipeline crash returns 503, never a traceback; Gemini timeout 30 s |
| Prompt injection | Customer text sits in an escaped, delimited data block marked "data, not instructions"; the validator enforces the rules whatever the model writes |
| Human in the loop | The quote is never sent to the customer and is always labelled a draft for engineer approval |
| Admin | `X-Admin-Token` checked with constant-time comparison; if no token is configured, a random one is generated at startup; 5 failed attempts per IP per minute lead to 429 |
| Web | CORS allowlist, `nosniff` and `no-referrer` headers, `/review` cannot be framed (`frame-ancestors 'none'`) while `/embed` stays frameable, no innerHTML with data |
| GDPR | Consent text tells the customer their data is processed with an AI assistant (Google Gemini) and checked by engineers; only name and description go into the prompt, never the email |

## 7. Tests

Run `uv run pytest -q` (all offline).
- `test_models.py`: payload validation and catalogue drift
- `test_retrieval.py`: seed data integrity, retrieval ranking and coverage, DB round-trip
- `test_rules.py`: scope and missing-input cases
- `test_validator.py`: one test per rule, plus false-positive guards
- `test_policy.py`: arithmetic, the hours band, and agreement between the prompt rules and the validator band
- `test_agent.py`: mock validity for every service, fallback and retry paths, injection resistance, service inference, prompt contents and escaping
- `test_api.py`: complete, missing-data and out-of-scope flows; 422, 413, 400, 429 and 503; honeypot; admin auth; catalog; static pages; `.env` loading
- `e2e/test_widget.py` (Playwright, Chromium): widget render, complete and missing submissions, no prices in the customer UI, mobile layout, DE toggle, review page

Playwright needs one-time setup: `uv run playwright install chromium`.

## 8. Configuration & running

Environment variables (see `.env.example`): `LLM_MODE` (auto|gemini|mock), `GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `ADMIN_TOKEN`, `DB_PATH`, `CORS_ORIGINS`, `RATE_LIMIT_PER_MIN`. Setup: `uv sync`. `.env` in the repo root is read at startup; real environment variables win.

Run: `uv run uvicorn --factory app.main:create_app --reload`, then open `http://127.0.0.1:8000/demo` (form) and `/review` (engineer view, token = `ADMIN_TOKEN`). If `ADMIN_TOKEN` is empty, a one-time token is generated and printed in the startup log. The factory pattern means importing `app.main` creates no database and reads no `.env`. Behind a reverse proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>` so the per-IP limits see real clients. Gemini usage is capped by `LLM_MAX_CONCURRENT` (default 4) and `LLM_DAILY_LIMIT` (default 500); past either cap, requests fall back to the mock. With no `GEMINI_API_KEY` the app runs fully offline in mock mode.

Model choice: the default is `gemini-3.5-flash-lite`. It is stable and on the free tier. In live tests it took about 2.5 s per inquiry and its drafts passed the validator on the first attempt. Larger flash models were overloaded on the free tier (503 or 504 errors after 26–60 s) and would have fallen back to the mock.

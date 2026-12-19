# Architecture

Engineering Inquiry Web Tool & Quote Agent. An SME puts an inquiry form on its homepage. An AI agent turns each inquiry into an internal summary, a readiness assessment with feedback to send back to the customer, and a draft quote with a task checklist. The quote is based on the SME's past quotes, and a rule-based validator checks it before anyone sees it.

> This file describes the codebase as it is **now**. Sections are updated in place whenever something changes.

## 1. Overview

The app is English-only: UI, labels, keywords, Gemini prompt and data. German was removed on purpose, and the catalogue labels are the place to add it back.

Status: feature-complete prototype. Embeddable widget → FastAPI → intake assessment + retrieval + LLM draft + policy adjustments + validator → SQLite, with an engineer review page. 232 tests (unit, API, browser E2E).

Core principle: **the code decides and the LLM only writes**. Code decides scope, what is missing or assumed, readiness, adjustment lines and all arithmetic. The LLM (Google Gemini) writes the summary, the customer feedback and the draft quote lines, and also reads pasted text and drawings into form fields. A deterministic validator checks every draft. If the model is unavailable or keeps failing validation, a mock generator with no LLM takes over.

Intake model: the form is organised in six pillars, **geometry, material, loads, supports and boundary conditions, design basis (standards), deliverable level**. One flat field set, `IntakeFields`, backs all of them. Each depth field can be answered, or marked "not sure" (`assume`) so the engineer proposes a value and the quote records it as an assumption. Every filled field can carry a provenance (`user_form`, `nl_text`, `vision_drawing`).

Final-review fixes now in the code:
- `operating_conditions` counts as provided when ticked, or when a design pressure or temperature is given.
- The 3D CAD rebuild applies to 2D drawings only when a requested service needs a 3D model. A rough sketch always triggers it, and a CAD model or existing FEA model never does. Complete pressure-vessel and Eurocode 3 inquiries with drawings can therefore reach FIXED_QUOTE_READY.
- `init_db` upserts the seed quotes on every start, so a stale local DB picks up `actual_hours` and `lessons`.
- A wrong admin token on the import route counts toward the 5-attempt lockout inside the size guard, and a locked IP gets a 429 before its body is read.
- Requested extra scope goes into the Gemini prompt. The printed quote marks it "Not priced unless listed above — engineer to confirm".

## 2. Repository layout

| Path | Purpose |
|---|---|
| `ARCHITECTURE.md` | This document |
| `README.md` | Quick start, embedding, tests |
| `scripts/` | `make_submission.sh` (builds the submission ZIP), `screenshots.py`, `make_samples.py` (renders the sample drawings `drawing_bracket.png` and `drawing_vessel.pdf` with Playwright), `make_quote_pdf.py` (renders the synthetic `legacy_quote.pdf`) |
| `pyproject.toml`, `uv.lock` | uv project (`requires-python >= 3.12`), pinned deps |
| `.env.example` | Every environment variable with safe defaults |
| `app/config.py` | `Settings` (frozen dataclass) + `load_settings()` from env |
| `app/catalog.py` | Single source of truth for the domain: services, inputs, standards, deliverables, the `FIELDS` depth-field table (label, pillar, kind, applicable services, assumption text, quick-reply chips), keyword lists, English labels |
| `app/models.py` | Pydantic models: `IntakeFields` (shared flat fields), `InquiryIn` (full submission), `IntakeDraft` (partial, for live calls), `AgentDraft` (`Quote`, `LineItem`, `ChecklistItem`), `InquiryResponse`; `DraftContext` dataclass |
| `app/intake.py` | `assess()`: provided / assumed / missing per field, readiness, feedback, quick replies, two-phase flag |
| `app/extract.py` | Paste-text and drawing auto-fill: Gemini `extract_json` plus a rule-based fallback, and the non-clobbering `merge` |
| `app/advisor.py` | Anonymised "also consider" suggestions from past quotes |
| `app/ingest.py` | Historical-quote import (JSON / CSV / PDF) into validated `HistoricalQuote` objects |
| `app/risk.py` | Under-quote flags from historical hour overruns |
| `app/db.py` | SQLite access: schema, seeding from JSON, inquiry save/get/list, `add_quotes` (upsert) |
| `app/retrieval.py` | TF-IDF retrieval of similar historical quotes |
| `app/policy.py` | Quote policy: rate card, surcharges, tolerance, line-hour bounds, hours band, arithmetic, the fixed adjustment lines, and the prompt's pricing-rules text |
| `app/rules.py` | Deterministic scope gate; `missing_inputs` delegates to `assess()` |
| `app/validator.py` | Deterministic validator for AI-drafted quotes (10 rules) |
| `app/agent.py` | Pipeline orchestration: scope → service inference → assess → retrieval → LLM draft → policy → validate → retry → fallback |
| `app/llm/mock.py` | `MockClient`: deterministic draft built from precedents (offline fallback); `extract_json` returns `None` |
| `app/llm/gemini.py` | `GeminiClient` (`generate_draft`, `extract_json`), `loose_schema`, `build_prompt` |
| `app/main.py` | FastAPI app factory `create_app()`: size guard, throttle, admin check, public/admin routes, static pages; mounts the three routers |
| `app/routes/intake.py` | `/api/intake/validate`, `/parse-text`, `/parse-drawing` |
| `app/routes/advisor.py` | `/api/advisor` |
| `app/routes/ingest.py` | `/api/admin/quotes/import` |
| `app/static/widget.js` | `<inquiry-widget>` Web Component (Shadow DOM, English): the embeddable form |
| `app/static/embed.html` | Widget-only page for `<iframe>` embedding |
| `app/static/demo.html` | Fictional SME homepage showing the one-line embed |
| `app/static/review.html` | Engineer review page (admin token): readiness, summary, draft quote, checklist, validator report, print template |
| `data/historical_quotes.json` | 15 synthetic, anonymised historical quotes (seed data), with `actual_hours` and `lessons` |
| `data/samples/` | Demo inputs: `drawing_bracket.png`, `drawing_vessel.pdf`, `quotes_export.json`, `quotes_export.csv`, `legacy_quote.pdf` |
| `tests/` | pytest suite; `conftest.py` provides `make_inquiry()` factory |
| `tests/e2e/` | Playwright browser tests against a live uvicorn server |

## 3. Request flow

HTTP: the widget sends `POST /api/inquiries` with the `InquiryIn` JSON. `app/main.py` then checks, in order: size guard (20 KB), rate limit, honeypot, `run_pipeline`, save to SQLite, then the reply. The reply holds only `{inquiry_id, status, customer_message, missing_inputs (labels), readiness, assumptions}`, never a quote or price. Engineers read the full result through the admin endpoints on `/review`.

While the customer fills the form, the widget calls the live endpoints (section 4, API): `/api/intake/validate` on every change for the readiness meter and feedback, `/api/advisor` for suggestions, and `/api/intake/parse-text` and `/parse-drawing` for auto-fill.

`run_pipeline(inq, quotes, client)` in `app/agent.py`:

1. **Scope gate.** `is_in_scope`. For free text, the check uses the engineering keywords plus every service's keywords. If out of scope, stop with status `out_of_scope` and no draft.
2. **Service inference.** For free-text requests with no ticked services, infer services from the catalogue keywords, or else take the top retrieved quote's services. An effective inquiry copy is used from here on.
3. **Assessment.** `assess(eff)` (section 4, Intake) gives the missing codes, assumptions, feedback, readiness and the two-phase flag.
4. **Retrieval.** `retrieve(eff, quotes)` gives the precedents.
5. **Draft, policy and validate.** The client drafts. `_apply_policy` then runs in this order: strip any `POLICY` lines the model wrote → append `policy.adjustments(...)` → recompute subtotal, surcharge and total → append the intake assumptions (and the two-phase note and a checklist step) to `assumptions`. Last, `validate()` checks the result. If there are violations, the client gets one retry with the violations fed back, each naming the exact label it must quote.
6. **Fallback.** The mock client is never retried, because its output is deterministic. If the retry still fails, `MockClient` drafts instead (and goes through the same policy step), with `fallback_used=True` and a short `fallback_reason`. A client exception (network, timeout, 429/503, malformed JSON) skips the retry and goes straight to the mock, so the customer is never left waiting. If even the mock draft fails validation (for example, no matching past quote), `fallback_reason` tells the engineer to prepare the quote by hand.
7. **Result.** `PipelineResult` holds status (`needs_info` if inputs are missing, else `ready_for_review`), missing codes and labels, retrieved ids, draft, final violations, llm_mode, fallback flag and reason, attempts, effective services, `readiness`, `assumptions`, `feedback`, `two_phase` and `risk_flags` (from `risk.flags(retrieved)`).

The result builds its own customer-facing output. `customer_message` holds the decline for out-of-scope requests and the draft's `customer_feedback` otherwise. `record()` returns the JSON that gets stored. `THANKS` is the honeypot reply. `PipelineResult` takes keyword arguments only.

## 4. Components

**Intake models (`app/models.py`).** `IntakeFields` is one flat set of fields shared by the full inquiry and the partial draft:
- company, country, `services`, `standards`, `inputs`, `deliverables`, `urgency`
- depth fields: `material_grade`, `load_case_bucket`, `load_summary`, `design_pressure_bar`, `design_temp_c`, `fluid_medium`, `corrosion_allowance_mm`, `frequency_range_hz`, `target_load_cycles`, `thermal_regime`, `support_description`, `nonlinear_contact`, `deliverable_level`
- `assume`: field codes the customer marked "not sure"
- `provenance`: field code → `user_form` | `nl_text` | `vision_drawing`
- `extra_scope`: up to 10 short strings, the advisor suggestions the customer added

It strips whitespace, rejects unknown codes, bounds numbers and de-duplicates the list fields. `InquiryIn` adds name, email (regex), description (10–3000 characters), strict-boolean consent (must be true) and the `website` honeypot. `IntakeDraft` adds the same contact fields as optional and has no honeypot; the live endpoints use it. The code `Literal` types are built from the catalogue keys, and a test guards against drift. `AgentDraft` is the JSON contract the LLM must return, and is also passed to Gemini as the response schema.

**Catalogue (`app/catalog.py`).** Six services: `FEA_STATIC`, `FATIGUE`, `STEEL_EC3`, `PRESSURE_VESSEL`, `MODAL`, `THERMAL`. Each one lists its required inputs. Inputs include `sketch` and `existing_fea`. `FIELDS` is the table of depth fields: label, pillar, kind (text, number, select, bool), applicable services, `optional` flag, `assume_text` and quick-reply chips. `label(code)` returns the English label for fields, inputs, services, deliverables and `project_description`. The pillar `standards` holds the `pressure_standard` field.

**Intake (`app/intake.py`).** `assess(inq)` works on `InquiryIn` or `IntakeDraft` and returns `Intake(missing, missing_labels, assumptions, feedback, readiness, completion_pct, two_phase)`.
- Needed fields: the project description, one geometry input, operating conditions where a service requires them, and every non-optional depth field whose services match.
- Each needed field is tri-state: **provided** (value set, or a legacy input tick such as `material_spec` or `boundary_conditions`; geometry counts any of CAD, 2D drawings, sketch, existing FEA; `pressure_standard` counts any pressure standard), **assumed** (code in `assume`; its `assume_text` goes into `assumptions` and a warning), or **missing** (a blocker).
- Feedback items are `{severity, pillar, field, message, quick_replies}`. A missing field gets the field's chips plus a "Not sure — engineer to propose" chip that sets the assumption.
- Warnings: only 2D drawings or a sketch means the 3D model must be rebuilt (`policy.needs_cad_rebuild`). `two_phase` is true when only a sketch is supplied and the deliverable is auditable; the advice is feasibility first, verification once geometry is confirmed.
- Readiness: `INCOMPLETE` (no service, or anything missing) → `BUDGETARY_READY` (all answered, but with assumptions, a CAD rebuild or two-phase) → `FIXED_QUOTE_READY`. `completion_pct` counts assumed fields at half weight.

**Quote policy (`app/policy.py`).** One module owns every pricing number and the arithmetic:
- `RATES` and `SURCHARGE`
- `TOL` (0.01), `LINE_HOURS` (0.5–80) and `BAND` (0.7–1.3)
- `amount(role, hours)` and `totals(amounts, urgency)`
- `hours_band(services, retrieved)`
- `adjustments(inq)`: the fixed effort lines the code adds, each with `source_quote_ids == ["POLICY"]`: 3D CAD reconstruction (6 h engineer, when only 2D drawings or a sketch), additional load cases (8 h for 3–5, 20 h for 6 or more), nonlinear contact (10 h senior engineer), and for auditable deliverables auditable documentation (8 h) plus verification review (4 h senior engineer)
- `prompt_rules(urgency)`, the pricing-rules text inserted into the Gemini prompt, including the exact 70–130 % hours band and the instruction not to add or cite these adjustment lines

The validator, the mock and the prompt all read from this module, so the model is told exactly the rules it is checked against. `catalog.py` re-exports `RATES` and `SURCHARGE`.

**Extraction (`app/extract.py`).** Turns pasted text or an uploaded drawing into `IntakeFields` values.
- `from_text(text, client)` and `from_drawing(data, mime, client)` call `client.extract_json` with an all-optional `Extraction` schema (the fields plus free-text `hints`). The prompt says never to invent numbers.
- `from_text` falls back to `rule_based(text)` (regex for grade, bar, °C, load cases, cycles, Hz, supports, services, standards, inputs, urgency, thermal regime, deliverable level) when the client is the mock or fails; on a client error it adds a "AI reading unavailable" hint. `from_drawing` has no rule-based path: without the live model it returns no fields and a hint.
- Drawing scope is limited to `DRAWING_FIELDS` (material grade, pressure, temperature, medium, corrosion allowance, supports, inputs); `drawings_2d` is always added to `inputs`. Loads are never guessed from a drawing.
- Every value is re-validated through `IntakeDraft`; invalid values and list members are dropped. Hints are de-duplicated, cut to 200 characters and capped at 5. `risk_hints` adds keyword hints (rotating equipment, outdoor or crane loads, welds under cyclic load).
- `merge(current, fields, provenance, source)` fills fields without overwriting user-owned values (provenance `user_form`, or a value with no provenance). List fields are unioned. It returns the new state and provenance.

**Advisor (`app/advisor.py`).** `suggest(draft, quotes)` returns up to 6 `{id, text}` suggestions of the form "Similar X projects also included: …" from the retrieved quotes' non-documentation lines, plus "Past similar projects noted: …" lessons. Per service it takes at most 2 tasks and interleaves services round-robin. It skips generic tasks (review, report, meeting, kick-off, admin) and anything already in `extra_scope`. `safe(text, sectors)` anonymises: it rejects any text with a currency amount, "k" amounts, `HQ-` ids, email, phone, an hours figure, or a client sector name.

**Ingest and risk (`app/ingest.py`, `app/risk.py`).** `from_json`, `from_csv` (one row per line item, grouped by `quote_id`; the total is derived) and `from_pdf` (Gemini `extract_json` with the `HistoricalQuote` schema; mock mode reports that the live model is needed; a non-`%PDF` file is rejected) all end in the same validation. `HistoricalQuote` checks the id pattern, rates equal the card rate, hours are positive, NaN and infinity are rejected, line services are within the quote's services, `total_eur` matches the recomputed total, and no free text contains a price, quote id, email or phone number (text screening, reusing the validator's patterns). Bad rows are reported as `{id, error}` and good rows are kept. `db.add_quotes` upserts (`INSERT OR REPLACE`). `risk.flags(retrieved)` returns one internal hint when the retrieved quotes' `actual_hours` exceeded quoted hours by more than 15 % on average; it appears on the review page only.

**API (`app/main.py`, `app/routes/`).** `create_app(settings=None, client=None)` opens one SQLite connection, loads the quotes once, and picks the LLM client once at startup. The size guard is pure ASGI, and `throttle(key, limit)` is a per-IP, per-bucket sliding 60-second window kept in memory.

| Route | Access | Throttle bucket (per IP per minute) | Purpose |
|---|---|---|---|
| `POST /api/inquiries` | public | bare IP, `RATE_LIMIT_PER_MIN` (10) | submit an inquiry |
| `POST /api/intake/validate` | public | `validate`, 60 | `assess()` result for an `IntakeDraft` |
| `POST /api/intake/parse-text` | public | `parse`, 30 | text → fields, provenance, hints, llm mode |
| `POST /api/intake/parse-drawing` | public | `drawing`, 6 | PNG, JPG or PDF drawing → fields (same reply shape) |
| `POST /api/advisor` | public | `advisor`, 60 | anonymised suggestions for an `IntakeDraft` |
| `GET /api/catalog` | public | none | services, inputs, standards, deliverables, urgency and the depth `fields`, as `{code, label, …}` |
| `GET /api/health` | public | none | status and `llm_mode` |
| `GET /api/inquiries` | admin (`X-Admin-Token`) | `admin` failures, 5 | list inquiries |
| `GET /api/inquiries/{id}` | admin | `admin` failures, 5 | full result for one inquiry |
| `GET /api/historical-quotes` | admin | `admin` failures, 5 | the stored quotes |
| `POST /api/admin/quotes/import` | admin | `import`, `RATE_LIMIT_PER_MIN` | `{format: json|csv|pdf, content}` (base64 for pdf) → `{imported, replaced, errors}`; duplicate ids in one batch: last wins; refreshes the in-memory quotes |
| `/widget.js`, `/embed`, `/demo`, `/review` | static | none | widget and pages; `/` redirects to `/demo` |

Body size caps: 20 KB by default. `/api/intake/parse-drawing` allows 8 MB (the decoded file is capped at 5.5 MB, and its type and magic bytes are checked). `/api/admin/quotes/import` allows 8 MB only when the request carries a valid admin token; otherwise it gets the 20 KB cap. The cap applies to both `Content-Length` and streamed bytes. The admin check counts only failed attempts.

**Widget (`app/static/widget.js`).** A custom element `<inquiry-widget api-base="">` in a Shadow DOM, so the host site's CSS can't break it and its CSS can't leak out. It loads `/api/catalog` and renders:
- the six pillars as form sections; fields appear only for the selected services
- a "Not sure — engineer to propose" assume toggle per field
- a sticky readiness meter (level and percentage), fed by `/api/intake/validate`, with feedback items and quick-reply chips that fill a field or set the assumption
- a paste box ("describe it in your own words") and a drawing upload that call the parse endpoints, with a status line
- "from text" / "from drawing" badges next to auto-filled fields, driven by `provenance`
- an advisor side panel with "add" buttons that put suggestions into `extra_scope` (maximum 10)

It shows field errors for 422 responses and a retry message for 429. After submitting it shows the readiness and assumptions. Results appear in a `role=status` box that takes focus. The widget never shows prices. All DOM text is set with `textContent`, so there is no innerHTML XSS.

**Embedding on the SME homepage.** Either `<script src="https://HOST/widget.js" defer></script><inquiry-widget api-base="https://HOST"></inquiry-widget>`, or `<iframe src="https://HOST/embed">`. Allowed origins come from `CORS_ORIGINS`. No `X-Frame-Options` header is set, so the iframe embed keeps working.

**Review page (`app/static/review.html`).** Lists inquiries with status, the effective (inferred) services, LLM mode and the fallback flag. Each detail view shows:
- the readiness badge, and a two-phase note when it applies
- an "Internal risk" box with the risk flags
- the internal summary
- missing inputs and the intake feedback
- retrieved precedents
- the draft quote table, labelled "DRAFT — requires engineer approval", with lines the code added tagged "policy adjustment" (the `POLICY` source)
- assumptions and exclusions
- the checklist
- the validator result
- the fallback reason
- the exact message sent to the customer, which is stored with the result (including decline texts)

A "Print quote" button builds a print-only template (company header, quote table, assumptions, signature lines) and calls `window.print()`.

**Rules (`app/rules.py`).** `is_in_scope(inq)` returns true when any service is ticked. Otherwise the description must contain an engineering keyword and no out-of-scope keyword. The engineering check uses `ENGINEERING_KEYWORDS` plus all service keywords. Matching is whole-word for keywords of 3 characters or fewer and word-prefix for longer ones. `missing_inputs(inq)` returns `assess(inq).missing`, in the order geometry, operating conditions, depth fields, project description.

**LLM clients (`app/llm/`).** Both clients expose `name`, `generate_draft(ctx: DraftContext) -> dict` and `extract_json(...)`.
- **`MockClient`.** For each service it copies line items from the first retrieved quote containing that service, at card rates, citing that quote, with the urgency surcharge applied. It writes the summary and the feedback (missing labels verbatim, never money) from templates, and includes the intake assumptions. `extract_json` returns `None`, so callers use the rule-based path.
- **`GeminiClient`.** Calls `google-genai` `generate_content` with `response_mime_type=application/json`, with a 30 s timeout, behind the concurrency and daily caps. `generate_draft` uses `response_json_schema=AgentDraft`. `extract_json(prompt, schema, file_bytes, mime)` sends the schema through `loose_schema`, which drops value constraints Gemini cannot serve (pattern, min/max, length, format); pydantic re-validates the output. The draft prompt contains the role, the rate card (for line items only), the retrieved quotes without amounts, the citation and coverage rules, the validator rules in plain words, the missing labels, the fields marked "not sure", and previous violations. Customer text goes inside an escaped `<customer_inquiry>` data block. The prompt also says to greet the customer by full name without guessing gender or adding titles, and not to claim that files were reviewed. `get_client(settings)` (in `app/agent.py`) selects mock, gemini or auto (Gemini if `GEMINI_API_KEY` is set).

**Retrieval (`app/retrieval.py`).** `retrieve(inq, quotes, k=3)` first takes the best-matching quote for each requested service, so every service has a precedent. It then fills up to `max(k, len(services))` by TF-IDF cosine over title, description, services and standards, with ties broken by quote id.

**Validator (`app/validator.py`).** `validate(draft, inq, retrieved, missing) -> list[str]` returns tagged violations; an empty list means valid. Rules:
1. Schema
2. Rate card
3. Arithmetic, surcharge and currency
4. Every non-policy line cites a retrieved quote
5. Exact service coverage
6. Hours plausibility: 0.5–80 h per line, and the total of non-policy hours within [0.7×min, 1.3×max] of the retrieved precedents per service
7. The checklist contains a review step
8. Customer text is non-empty, has no price, currency or HQ- id, and names every missing input. Bare numbers are deliberately not flagged, because labels such as "AD 2000" must appear.
9. No email or phone in the internal summary. ISO dates are not treated as phone numbers.
10. Every intake assumption from `assess()` appears in the quote's assumptions

POLICY check (part of the grounding rule): a line citing `POLICY` must cite only `POLICY`. The multiset of `(task, service, role, hours)` over all POLICY lines must equal `policy.adjustments(inq)` exactly (a `Counter` comparison), so the model can neither invent nor drop adjustment lines.

## 5. Data

SQLite (`DB_PATH`, `:memory:` in tests). Table `historical_quotes(id, data JSON)` is seeded from `data/historical_quotes.json` when empty, and grows through the admin import (`INSERT OR REPLACE` on the id). Table `inquiries(id, created_at, payload JSON, status, result JSON, llm_mode, fallback_used)` stores each submission with its full pipeline result, including readiness, feedback and risk flags.

The 15 seed quotes (`HQ-2025-001`…`015`) cover all six services, at least twice each, and include 3 multi-service jobs. Sectors are anonymised, every line item is tagged with a service and role, and `total_eur = Σ hours×rate × (1+surcharge)`. Every line carries `actual_hours` (the hours really spent, used for the under-quote flags), and every quote has `lessons` (short notes, used by the advisor).

`data/samples/` holds demo inputs: two synthetic drawings (`drawing_bracket.png`, `drawing_vessel.pdf`) for the drawing upload, and `quotes_export.json`, `quotes_export.csv` and `legacy_quote.pdf` for the admin import. They are produced by `scripts/make_samples.py` and `scripts/make_quote_pdf.py` (Playwright).

## 6. Guardrails

| Layer | Guardrail |
|---|---|
| Input | Pydantic `InquiryIn` / `IntakeDraft`: types, lengths and numeric bounds (email ≤254 characters), known codes only, email regex, strict-boolean consent required; NaN and infinity rejected in imported quotes |
| Abuse | Per-IP, per-bucket rate limits (submit 10/min on the bare IP, validate 60, advisor 60, parse 30, drawing 6, admin failures 5); the submit limit applies before the honeypot check, so bots are throttled too; honeypot field (silent 200, nothing stored); 20 KB body cap by default, 8 MB only for parse-drawing and for quote import with a valid admin token, enforced on both Content-Length and streamed bytes (413); uploads checked for type and magic bytes |
| Decisions | Scope, missing and assumed fields, readiness and the adjustment lines decided by deterministic code, never by the LLM |
| Grounding | Retrieval of precedents; every non-policy quote line must cite a retrieved quote; policy lines must match `policy.adjustments` exactly |
| Output | 10-rule validator (arithmetic, rate card, citations, coverage, hours band, review step, no price or ID leak to the customer, no PII in the summary, assumptions recorded) |
| Extraction | Model output is re-validated field by field; user-entered values are never overwritten; drawing reading limited to a few fields and never guesses loads; extraction hints are capped |
| Advisor | Suggestions are checked by `safe()`: no amounts, hours, quote ids, contact data or client sectors |
| Import | Admin only; each quote re-validated (rate card, totals, free-text screening); bad rows reported, not stored |
| Robustness | Gemini concurrency and daily-call caps (past them, requests fall back to the mock); one retry with violations fed back, then deterministic mock fallback; failed AI extraction falls back to rules or a hint; a pipeline crash returns 503, never a traceback; Gemini timeout 30 s |
| Prompt injection | Customer text sits in an escaped, delimited data block marked "data, not instructions"; the validator enforces the rules whatever the model writes |
| Human in the loop | The quote is never sent to the customer and is always labelled a draft for engineer approval |
| Admin | `X-Admin-Token` checked with constant-time comparison; if no token is configured, a random one is generated at startup; 5 failed attempts per IP per minute lead to 429 |
| Web | CORS allowlist, `nosniff` and `no-referrer` headers, `/review` cannot be framed (`frame-ancestors 'none'`) while `/embed` stays frameable, no innerHTML with data |
| GDPR | Consent text tells the customer their data is processed with an AI assistant (Google Gemini) and checked by engineers; only name and description go into the draft prompt, never the email |

## 7. Tests

Run `uv run pytest -q` (all offline). Count: `uv run pytest -q --co -q | tail -1` lists per-file counts; they add up to 232.
- `test_models.py`: payload validation, new intake fields and catalogue drift
- `test_intake.py`: `assess()` tri-state, readiness levels, feedback and quick replies, CAD-rebuild and two-phase warnings
- `test_extract.py`: Gemini and rule-based extraction, drawing scope, hints cap, risk hints, merge never overwriting user input
- `test_advisor.py`: relevance, anonymisation (`safe()`), round-robin, `extra_scope` exclusion
- `test_ingest.py`: JSON, CSV and PDF import, BOM, NaN, text screening, bad-row reporting
- `test_retrieval.py`: seed data integrity, retrieval ranking and coverage, DB round-trip
- `test_rules.py`: scope and missing-input cases
- `test_validator.py`: one test per rule, the POLICY Counter check, and false-positive guards
- `test_policy.py`: arithmetic, the hours band, and agreement between the prompt rules and the validator band
- `test_agent.py`: mock validity for every service, fallback and retry paths, policy lines and totals, injection resistance, service inference, prompt contents and escaping
- `test_api.py`: complete, missing-data and out-of-scope flows; 422, 413, 400, 429 and 503; honeypot; admin auth; catalog; intake, advisor and import endpoints with throttles and size caps; static pages; `.env` loading
- `e2e/test_widget.py` (Playwright, Chromium): widget render, pillar sections, readiness meter, assume toggles, paste, advisor panel, print and policy marks, no prices in the customer UI, mobile layout, review page

Playwright needs one-time setup: `uv run playwright install chromium`.

## 8. Configuration & running


Environment variables (see `.env.example`): `LLM_MODE` (auto|gemini|mock), `GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `ADMIN_TOKEN`, `DB_PATH`, `CORS_ORIGINS`, `RATE_LIMIT_PER_MIN`. Setup: `uv sync`. `.env` in the repo root is read at startup; real environment variables win.

Run: `uv run uvicorn --factory app.main:create_app --reload`, then open `http://127.0.0.1:8000/demo` (form) and `/review` (engineer view, token = `ADMIN_TOKEN`). If `ADMIN_TOKEN` is empty, a one-time token is generated and printed in the startup log. The factory pattern means importing `app.main` creates no database and reads no `.env`. Behind a reverse proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy ip>` so the per-IP limits see real clients. Gemini usage is capped by `LLM_MAX_CONCURRENT` (default 4) and `LLM_DAILY_LIMIT` (default 500); past either cap, requests fall back to the mock. With no `GEMINI_API_KEY` the app runs fully offline in mock mode.

Model choice: the default is `gemini-3.5-flash-lite`. It is stable and on the free tier. In live tests it took about 2.5 s per inquiry and its drafts passed the validator on the first attempt. Larger flash models were overloaded on the free tier (503 or 504 errors after 26–60 s) and would have fallen back to the mock.

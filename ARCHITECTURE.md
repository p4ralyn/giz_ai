# Architecture

Engineering Inquiry Web Tool & Quote Agent. An SME puts an inquiry form on its homepage. An AI agent turns each inquiry into an internal summary, a list of missing inputs to send back to the customer, and a draft quote with a task checklist. The quote is based on the SME's past quotes, and a rule-based validator checks it before anyone sees it.

> This file describes the codebase as it is **now**. Sections are updated in place whenever something changes.

## 1. Overview

Status: core logic in place (catalogue, models, historical quotes + retrieval, scope/missing-input rules, validator). Agent pipeline (mock + Gemini clients, retry, fallback) in place. API and widget in progress.

Core principle: **the code decides and the LLM only writes**. Code decides scope, missing inputs and arithmetic. The LLM (Google Gemini) writes the summary, the customer feedback and the draft quote. A deterministic validator checks every draft. If the model is unavailable or keeps failing validation, a mock generator with no LLM takes over.

## 2. Repository layout

| Path | Purpose |
|---|---|
| `ARCHITECTURE.md` | This document |
| `README.md` | Short intro |
| `.githooks/commit-msg` | Strips AI attribution lines from commit messages |
| `.gitignore` | Ignores secrets, build artifacts, local-only docs |
| `pyproject.toml`, `uv.lock`, `.python-version` | uv project, Python 3.12, pinned deps |
| `.env.example` | Every environment variable with safe defaults |
| `app/config.py` | `Settings` (frozen dataclass) + `load_settings()` from env |
| `app/catalog.py` | Single source of truth for the domain: services, inputs, standards, deliverables, rates, surcharges, keyword lists, EN/DE labels |
| `app/models.py` | Pydantic models: `InquiryIn`, `AgentDraft` (`Quote`, `LineItem`, `ChecklistItem`), `InquiryResponse`; `DraftContext` dataclass |
| `app/db.py` | SQLite access: schema, seeding from JSON, inquiry save/get/list |
| `app/retrieval.py` | TF-IDF retrieval of similar historical quotes |
| `app/rules.py` | Deterministic scope gate and missing-input check |
| `app/validator.py` | Deterministic validator for AI-drafted quotes (9 rules) |
| `app/agent.py` | Pipeline orchestration: scope → service inference → missing inputs → retrieval → LLM draft → validate → retry → fallback |
| `app/llm/mock.py` | `MockClient`: deterministic draft built from precedents (offline fallback) |
| `app/llm/gemini.py` | `GeminiClient` + `build_prompt`: Gemini structured-JSON drafting |
| `data/historical_quotes.json` | 15 synthetic, anonymised historical quotes (seed data) |
| `tests/` | pytest suite; `conftest.py` provides `make_inquiry()` factory |

## 3. Request flow

`run_pipeline(inq, quotes, client)` in `app/agent.py`:
1. **Scope gate.** `is_in_scope`. If out of scope, stop with status `out_of_scope` and no draft.
2. **Service inference.** For free-text requests with no ticked services, infer services from the catalogue keywords, or else take the top retrieved quote's services. An effective inquiry copy is used from here on.
3. **Missing inputs.** `missing_inputs(eff)` gives a list of codes.
4. **Retrieval.** `retrieve(eff, quotes)` gives the precedents.
5. **Draft and validate.** The client drafts and `validate()` checks it. On violations or an exception, the client gets a second attempt with the violations fed back. Raw exception text is never sent to the model.
6. **Fallback.** If it still fails, `MockClient` drafts instead, with `fallback_used=True` and a short `fallback_reason`.
7. **Result.** `PipelineResult` holds status (`needs_info` if inputs are missing, else `ready_for_review`), missing codes, retrieved ids, draft, final violations, llm_mode, fallback flag and reason, attempts, and effective services.

`customer_message(result, lang)` returns the polite EN/DE decline for out-of-scope requests, and otherwise the draft's `customer_feedback`.

## 4. Components

**Catalogue (`app/catalog.py`).** Six services: `FEA_STATIC`, `FATIGUE`, `STEEL_EC3`, `PRESSURE_VESSEL`, `MODAL`, `THERMAL`. Each one lists its required inputs, out of seven input types (CAD model, 2D drawings, load cases, material spec, boundary conditions, operating conditions, load spectrum). Rate card (EUR/h): senior engineer 120, engineer 95, documentation 75. Urgency surcharge: standard 0 %, express 20 %, urgent 40 %. `label(code, lang)` returns EN/DE labels for inputs, services and the extra missing items (`pressure_standard`, `project_description`).

**Models (`app/models.py`).** `InquiryIn` is the form payload. It checks the email by regex, requires consent to be true, rejects unknown codes and de-duplicates lists. `website` is a honeypot field. The code `Literal` types are built from the catalogue keys, and a test guards against drift between the two. `AgentDraft` is the JSON contract the LLM must return. It is also passed to Gemini as the response schema.

**Rules (`app/rules.py`).** `is_in_scope(inq)` returns true when any service is ticked. Otherwise the description must contain an engineering keyword and no out-of-scope keyword. Matching is whole-word for keywords of 3 characters or fewer and word-prefix for longer ones, in EN and DE. `missing_inputs(inq)` returns codes in catalogue order: required inputs not ticked, then `pressure_standard` (pressure vessel without EN 13445 / AD 2000 / ASME VIII), then `project_description` (under 30 characters).

**LLM clients (`app/llm/`).** Both clients expose `name` and `generate_draft(ctx: DraftContext) -> dict`.
- **`MockClient`.** For each service it copies line items from the first retrieved quote containing that service, at card rates, citing that quote, with the urgency surcharge applied. It writes the summary and the EN/DE feedback (missing labels verbatim, never money) from templates.
- **`GeminiClient`.** Calls `google-genai` `generate_content` with `response_mime_type=application/json` and `response_json_schema=AgentDraft`, with a 30 s timeout. The prompt contains the role, language rules, the rate card (for line items only), the retrieved quotes without amounts, the citation and coverage rules, the validator rules in plain words, the missing labels, and previous violations. Customer text goes inside an escaped `<customer_inquiry>` data block. `get_client(settings)` selects mock, gemini or auto (Gemini if `GEMINI_API_KEY` is set).

**Retrieval (`app/retrieval.py`).** `retrieve(inq, quotes, k=3)` first takes the best-matching quote for each requested service, so every service has a precedent. It then fills up to `max(k, len(services))` by TF-IDF cosine over title, description, services and standards, with ties broken by quote id.

**Validator (`app/validator.py`).** `validate(draft, inq, retrieved, missing) -> list[str]` returns tagged violations; an empty list means valid. Rules:
1. Schema
2. Rate card
3. Arithmetic, surcharge and currency
4. Every line cites a retrieved quote
5. Exact service coverage
6. Hours plausibility: 0.5–80 h per line, and the total within [0.7×min, 1.3×max] of the retrieved precedents per service
7. The checklist contains a review step
8. Customer text has no price, currency or HQ- id, and names every missing input
9. No email or phone in the internal summary. ISO dates are not treated as phone numbers.

## 5. Data

SQLite (`DB_PATH`, `:memory:` in tests). Table `historical_quotes(id, data JSON)` is seeded from `data/historical_quotes.json` when empty. Table `inquiries(id, created_at, payload JSON, status, result JSON, llm_mode, fallback_used)` stores each submission with its full pipeline result. The 15 quotes (`HQ-2025-001`…`015`) cover all six services, at least twice each, and include 3 multi-service jobs. Sectors are anonymised, every line item is tagged with a service and role, and `total_eur = Σ hours×rate × (1+surcharge)`.

## 6. Guardrails

_Not implemented yet._

## 7. Tests

Run `uv run pytest -q` (all offline).
- `test_models.py`: payload validation and catalogue drift
- `test_retrieval.py`: seed data integrity, retrieval ranking and coverage, DB round-trip
- `test_rules.py`: scope and missing-input cases
- `test_validator.py`: one test per rule, plus false-positive guards
- `test_agent.py`: mock validity for every service, fallback and retry paths, injection resistance, service inference, prompt contents and escaping

## 8. Configuration & running

Environment variables (see `.env.example`): `LLM_MODE` (auto|gemini|mock), `GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-3.8-flash`), `ADMIN_TOKEN`, `DB_PATH`, `CORS_ORIGINS`, `RATE_LIMIT_PER_MIN`. Setup: `uv sync`.

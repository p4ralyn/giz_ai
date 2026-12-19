# Architecture

Engineering Inquiry Web Tool & Quote Agent. An SME puts an inquiry form on its homepage. An AI agent turns each inquiry into an internal summary, a list of missing inputs to send back to the customer, and a draft quote with a task checklist. The quote is based on the SME's past quotes, and a rule-based validator checks it before anyone sees it.

> This file describes the codebase as it is **now**. Sections are updated in place whenever something changes.

## 1. Overview

Status: foundation in place (config, domain catalogue, data models). Pipeline, API and widget are in progress.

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
| `tests/` | pytest suite; `conftest.py` provides `make_inquiry()` factory |

## 3. Request flow

_Not implemented yet._

## 4. Components

**Catalogue (`app/catalog.py`).** Six services: `FEA_STATIC`, `FATIGUE`, `STEEL_EC3`, `PRESSURE_VESSEL`, `MODAL`, `THERMAL`. Each one lists its required inputs, out of seven input types (CAD model, 2D drawings, load cases, material spec, boundary conditions, operating conditions, load spectrum). Rate card (EUR/h): senior engineer 120, engineer 95, documentation 75. Urgency surcharge: standard 0 %, express 20 %, urgent 40 %. `label(code, lang)` returns EN/DE labels for inputs, services and the extra missing items (`pressure_standard`, `project_description`).

**Models (`app/models.py`).** `InquiryIn` is the form payload. It checks the email by regex, requires consent to be true, rejects unknown codes and de-duplicates lists. `website` is a honeypot field. The code `Literal` types are built from the catalogue keys, and a test guards against drift between the two. `AgentDraft` is the JSON contract the LLM must return. It is also passed to Gemini as the response schema.

## 5. Data

_Not implemented yet._

## 6. Guardrails

_Not implemented yet._

## 7. Tests

Run `uv run pytest -q`. `tests/test_models.py` covers payload validation, catalogue consistency and the German labels.

## 8. Configuration & running

Environment variables (see `.env.example`): `LLM_MODE` (auto|gemini|mock), `GEMINI_API_KEY`, `GEMINI_MODEL` (default `gemini-3.8-flash`), `ADMIN_TOKEN`, `DB_PATH`, `CORS_ORIGINS`, `RATE_LIMIT_PER_MIN`. Setup: `uv sync`.

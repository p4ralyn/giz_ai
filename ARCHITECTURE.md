# Architecture

Engineering Inquiry Web Tool & Quote Agent. An SME puts an inquiry form on its homepage. An AI agent turns each inquiry into an internal summary, a list of missing inputs to send back to the customer, and a draft quote with a task checklist. The quote is based on the SME's past quotes, and a rule-based validator checks it before anyone sees it.

> This file describes the codebase as it is **now**. Sections are updated in place whenever something changes.

## 1. Overview

Status: project setup only. No application code yet.

Core principle: **the code decides and the LLM only writes**. Code decides scope, missing inputs and arithmetic. The LLM (Google Gemini) writes the summary, the customer feedback and the draft quote. A deterministic validator checks every draft. If the model is unavailable or keeps failing validation, a mock generator with no LLM takes over.

## 2. Repository layout

| Path | Purpose |
|---|---|
| `ARCHITECTURE.md` | This document |
| `README.md` | Short intro |
| `.githooks/commit-msg` | Strips AI attribution lines from commit messages |
| `.gitignore` | Ignores secrets, build artifacts, local-only docs |

## 3. Request flow

_Not implemented yet._

## 4. Components

_Not implemented yet._

## 5. Data

_Not implemented yet._

## 6. Guardrails

_Not implemented yet._

## 7. Tests

_Not implemented yet._

## 8. Configuration & running

_Not implemented yet._

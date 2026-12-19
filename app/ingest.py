"""Historical quote import: JSON / CSV / PDF -> validated HistoricalQuote. Bad rows are reported, good ones kept."""
import csv
import datetime
import io
import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.catalog import RATES
from app.models import Role, ServiceCode, StandardCode
from app.policy import LINE_HOURS, SURCHARGE, totals
from app.validator import _EMAIL, _PRICE, _URL, _has_phone

_STD_REF = re.compile(r"\b(?:EN|DIN|ISO|ASME|AD|FKM)[ -]\d[\d.-]{0,8}(?: \d{4})?\b")  # EN 13445-3 2021: digits, not a phone


class HLine(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    task: str = Field(min_length=1, max_length=200)
    service: ServiceCode
    role: Role
    hours: float = Field(ge=LINE_HOURS[0], le=LINE_HOURS[1])
    rate: float
    actual_hours: float | None = Field(default=None, ge=0, le=2000)

    @model_validator(mode="after")
    def _rate(self):
        if self.rate != RATES[self.role]:
            raise ValueError(f"rate {self.rate} != card rate {RATES[self.role]} for {self.role}")
        return self


class HistoricalQuote(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)

    id: str = Field(pattern=r"^[A-Z]{2}-\d{4}-\d{3}$")
    client_sector: str = Field(min_length=1, max_length=100)
    services: list[ServiceCode] = Field(min_length=1)
    standards: list[StandardCode] = []
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(max_length=2000)
    line_items: list[HLine] = Field(min_length=1, max_length=40)
    urgency: Literal["standard", "express", "urgent"]
    total_eur: float
    duration_weeks: int = Field(ge=0, le=520)
    outcome: Literal["won", "lost"]
    lessons: list[str] = Field(default=[], max_length=5)

    @model_validator(mode="after")
    def _consistent(self):
        for s in [self.title, self.description, *self.lessons, *(li.task for li in self.line_items)]:
            if _PRICE.search(s) or _URL.search(s) or _EMAIL.search(s) or _has_phone(_STD_REF.sub("", s)):
                raise ValueError("free text contains a price, id, email, phone number or link")
        extra = {li.service for li in self.line_items} - set(self.services)
        if extra:
            raise ValueError(f"line service not in quote services: {sorted(extra)}")
        want = totals([li.hours * li.rate for li in self.line_items], self.urgency)[2]
        if abs(want - self.total_eur) > 0.01:
            raise ValueError(f"total_eur {self.total_eur} != recomputed {want}")
        return self


def _msg(e: ValidationError) -> str:
    x = e.errors()[0]
    return f"{'.'.join(str(p) for p in x['loc'])}: {x['msg']}".strip(": ")


def _validate(raws: list) -> tuple[list[HistoricalQuote], list[dict]]:
    ok, errors = [], []
    for raw in raws:
        rid = raw.get("id") if isinstance(raw, dict) else None
        try:
            ok.append(HistoricalQuote.model_validate(raw))
        except ValidationError as e:
            errors.append({"id": rid, "error": _msg(e)})
    return ok, errors


def from_json(text: str):
    try:
        data = json.loads(text)
    except ValueError as e:
        return [], [{"id": None, "error": f"invalid JSON: {e}"}]
    if isinstance(data, dict):
        data = data.get("quotes", [data])
    if not isinstance(data, list):
        return [], [{"id": None, "error": "expected a list of quotes"}]
    return _validate(data)


def _split(s: str) -> list[str]:
    return [p.strip() for p in (s or "").split(";") if p.strip()]


def from_csv(text: str):
    groups: dict[str, dict] = {}
    for row in csv.DictReader(io.StringIO(text.lstrip("\ufeff"))):
        row = {k: (v or "").strip() for k, v in row.items() if k}
        q = groups.get(row.get("quote_id", ""))
        if q is None:  # quote-level columns come from the first row
            q = groups[row.get("quote_id", "")] = {
                "id": row.get("quote_id"), "client_sector": row.get("client_sector"),
                "services": _split(row.get("services")), "standards": _split(row.get("standards")),
                "title": row.get("title"), "description": row.get("description"),
                "urgency": row.get("urgency"), "duration_weeks": row.get("duration_weeks"),
                "outcome": row.get("outcome"), "lessons": _split(row.get("lessons")), "line_items": [],
            }
        role = row.get("role")
        q["line_items"].append({
            "task": row.get("task"), "service": row.get("service"), "role": role, "rate": RATES.get(role, -1),
            "hours": row.get("hours"), "actual_hours": row.get("actual_hours") or None,
        })
    raws = []
    for q in groups.values():  # CSV carries no total: derive it, the model still re-checks the rest
        try:
            q["total_eur"] = totals([float(li["hours"]) * li["rate"] for li in q["line_items"]], q["urgency"])[2]
        except (ValueError, KeyError, TypeError):
            q["total_eur"] = 0  # bad hours/urgency: validation reports the real field
        raws.append(q)
    return _validate(raws)


_rates = ", ".join(f"{r} {v}" for r, v in RATES.items())
_sur = ", ".join(f"{u} {v}" for u, v in SURCHARGE.items())
PDF_PROMPT = ("Extract this engineering quote into the given JSON schema. Use ids like HQ-2024-101 if the document "
              "has none. If the document has no quote id, set id to an empty string. "
              f"Rates must be EUR/h: {_rates}. "
              f"total_eur = sum(hours*rate) x (1 + surcharge: {_sur}). Only output the JSON.")


def from_pdf(data: bytes, client, taken: set[str] = frozenset()):
    if not data.startswith(b"%PDF"):
        return [], [{"id": None, "error": "not a PDF file"}]
    try:
        out = client.extract_json(PDF_PROMPT, HistoricalQuote.model_json_schema(), data, "application/pdf")
    except Exception:
        return [], [{"id": None, "error": "PDF extraction failed"}]
    if out is None:
        return [], [{"id": None, "error": "PDF import needs the live AI model"}]
    raws = out.get("quotes", [out]) if isinstance(out, dict) else out
    if not isinstance(raws, list):
        return [], [{"id": None, "error": "expected a list of quotes"}]
    used, n, yr = set(taken), 900, datetime.date.today().year
    for r in raws:
        if isinstance(r, dict) and not str(r.get("id") or "").strip():
            while f"HQ-{yr}-{n + 1:03d}" in used:
                n += 1
            r["id"] = f"HQ-{yr}-{n + 1:03d}"
            used.add(r["id"])
    return _validate(raws)

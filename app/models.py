import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.catalog import DELIVERABLES, INPUTS, RATES, SERVICES, STANDARDS

# Literal types are built from catalog keys so they never drift.
ServiceCode = Literal[tuple(SERVICES)]
InputCode = Literal[tuple(INPUTS)]
StandardCode = Literal[tuple(STANDARDS)]
DeliverableCode = Literal[tuple(DELIVERABLES)]
Role = Literal[tuple(RATES)]

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class InquiryIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=254)
    company: str = Field(default="", max_length=100)
    country: str = Field(default="", max_length=60)
    services: list[ServiceCode] = []
    standards: list[StandardCode] = []
    inputs: list[InputCode] = []
    deliverables: list[DeliverableCode] = []
    urgency: Literal["standard", "express", "urgent"] = "standard"
    description: str = Field(min_length=10, max_length=3000)
    consent: StrictBool
    language: Literal["en", "de"] = "en"
    website: str = Field(default="", max_length=200)  # honeypot

    @field_validator("email")
    @classmethod
    def _email_ok(cls, v: str) -> str:
        if not _EMAIL.match(v):
            raise ValueError("invalid email")
        return v

    @field_validator("consent")
    @classmethod
    def _consent_true(cls, v: bool) -> bool:
        if not v:
            raise ValueError("consent required")
        return v

    @field_validator("services", "standards", "inputs", "deliverables")
    @classmethod
    def _dedupe(cls, v: list) -> list:
        return list(dict.fromkeys(v))


class LineItem(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    task: str
    service: ServiceCode
    role: Role
    hours: float
    rate: float
    amount: float
    source_quote_ids: list[str]


class Quote(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    line_items: list[LineItem]
    subtotal: float
    urgency_surcharge_pct: float
    total: float
    currency: str = "EUR"
    assumptions: list[str] = []
    exclusions: list[str] = []


class ChecklistItem(BaseModel):
    step: str
    role: str


class AgentDraft(BaseModel):
    internal_summary: str
    customer_feedback: str
    quote: Quote
    checklist: list[ChecklistItem]


class InquiryResponse(BaseModel):
    inquiry_id: int
    status: Literal["out_of_scope", "needs_info", "ready_for_review"]
    customer_message: str
    missing_inputs: list[str]


@dataclass
class DraftContext:
    inquiry: InquiryIn
    retrieved: list[dict]
    missing: list[str]
    violations: list[str] = field(default_factory=list)

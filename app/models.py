import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator

from app.catalog import DELIVERABLES, FIELDS, INPUTS, RATES, SERVICES, STANDARDS

if TYPE_CHECKING:
    from app.intake import Intake

# Literal types are built from catalog keys so they never drift.
ServiceCode = Literal[tuple(SERVICES)]
InputCode = Literal[tuple(INPUTS)]
StandardCode = Literal[tuple(STANDARDS)]
DeliverableCode = Literal[tuple(DELIVERABLES)]
FieldCode = Literal[tuple(FIELDS)]
Role = Literal[tuple(RATES)]

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class IntakeFields(BaseModel):
    """Shared field definitions for the full inquiry and the partial draft."""
    model_config = ConfigDict(str_strip_whitespace=True)

    company: str = Field(default="", max_length=100)
    country: str = Field(default="", max_length=60)
    services: list[ServiceCode] = []
    standards: list[StandardCode] = []
    inputs: list[InputCode] = []
    deliverables: list[DeliverableCode] = []
    urgency: Literal["standard", "express", "urgent"] = "standard"
    material_grade: str = Field(default="", max_length=60)
    load_case_bucket: Literal["1_2", "3_5", "6_plus"] | None = None
    load_summary: str = Field(default="", max_length=500)
    design_pressure_bar: float | None = Field(default=None, ge=0, le=1000)
    design_temp_c: float | None = Field(default=None, ge=-273, le=1500)
    fluid_medium: str = Field(default="", max_length=80)
    corrosion_allowance_mm: float | None = Field(default=None, ge=0, le=50)
    frequency_range_hz: str = Field(default="", max_length=60)
    target_load_cycles: str = Field(default="", max_length=60)
    thermal_regime: Literal["steady", "transient"] | None = None
    support_description: str = Field(default="", max_length=300)
    nonlinear_contact: bool | None = None
    deliverable_level: Literal["feasibility", "standard", "auditable"] | None = None
    assume: list[FieldCode] = []
    provenance: dict[str, Literal["user_form", "nl_text", "vision_drawing"]] = {}
    extra_scope: list[Annotated[str, StringConstraints(max_length=200)]] = Field(default=[], max_length=10)

    @field_validator("services", "standards", "inputs", "deliverables", "assume")
    @classmethod
    def _dedupe(cls, v: list) -> list:
        return list(dict.fromkeys(v))


class InquiryIn(IntakeFields):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=254)
    description: str = Field(min_length=10, max_length=3000)
    consent: StrictBool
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


class IntakeDraft(IntakeFields):
    """Partial inquiry for live validation / advisor / parsing: contact fields optional, no honeypot."""
    name: str = Field(default="", max_length=100)
    email: str = Field(default="", max_length=254)
    description: str = Field(default="", max_length=3000)
    consent: bool = False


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
    readiness: str = "INCOMPLETE"
    assumptions: list[str] = []


@dataclass
class DraftContext:
    inquiry: InquiryIn
    retrieved: list[dict]
    intake: "Intake"  # string: app.intake imports models, so no runtime import
    violations: list[str] = field(default_factory=list)

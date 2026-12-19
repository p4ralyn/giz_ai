"""Pipeline: scope -> infer -> missing -> retrieve -> draft (retry, mock fallback) -> validate."""
import copy
import logging
from dataclasses import asdict, dataclass, field

from app import policy, risk
from app.catalog import SERVICES
from app.config import Settings
from app.llm.gemini import GeminiClient
from app.llm.mock import MockClient
from app.models import DraftContext, InquiryIn
from app.retrieval import retrieve
from app.intake import assess
from app.rules import _has, is_in_scope
from app.validator import validate

log = logging.getLogger(__name__)


@dataclass(kw_only=True)
class PipelineResult:
    status: str
    missing: list[str]
    retrieved_ids: list[str]
    draft: dict | None
    violations: list[str]
    llm_mode: str
    fallback_used: bool
    fallback_reason: str | None
    attempts: int
    services: list[str] = field(default_factory=list)
    customer_message: str = ""
    missing_labels: list[str] = field(default_factory=list)
    readiness: str = "INCOMPLETE"
    assumptions: list[str] = field(default_factory=list)
    feedback: list[dict] = field(default_factory=list)
    two_phase: bool = False
    risk_flags: list[str] = field(default_factory=list)

    def record(self) -> dict:
        return asdict(self)


def get_client(s: Settings):
    if s.llm_mode == "mock" or (s.llm_mode == "auto" and not s.gemini_api_key):
        return MockClient()
    if not s.gemini_api_key:
        raise ValueError("GEMINI_API_KEY required when LLM_MODE=gemini")
    return GeminiClient(s.gemini_api_key, s.gemini_model, max_concurrent=s.llm_max_concurrent, daily_limit=s.llm_daily_limit)


def _infer_services(inq: InquiryIn, quotes: list[dict]) -> list[str]:
    hits = [c for c, s in SERVICES.items() if _has(inq.description, s["keywords"])]
    top = retrieve(inq, quotes, k=1) if quotes else []
    return hits or (list(top[0]["services"]) if top else [])


_TWO_PHASE_NOTE = "Two-phase offer: phase 1 feasibility on the rough sketch, phase 2 auditable verification once geometry and loads are confirmed"
_TWO_PHASE_STEP = {"step": "Prepare two-phase offer (feasibility first, auditable verification second)", "role": "senior_engineer"}


def _apply_policy(draft: dict, inq: InquiryIn, intake) -> dict:
    """Code, not the model, adds adjustment lines, recomputes totals and records assumptions."""
    draft = copy.deepcopy(draft)
    try:
        q = draft["quote"]
        items = [li for li in q["line_items"] if "POLICY" not in (li.get("source_quote_ids") or [])] + policy.adjustments(inq, intake)
        sub, pct, total = policy.totals([li["amount"] for li in items], inq.urgency)
        q.update(line_items=items, subtotal=sub, urgency_surcharge_pct=pct, total=total)
        extra = [*intake.assumptions, *([_TWO_PHASE_NOTE] if intake.two_phase else [])]
        q["assumptions"] = list(dict.fromkeys([*q.get("assumptions", []), *extra]))
        if intake.two_phase:
            draft["checklist"] = [*draft["checklist"], _TWO_PHASE_STEP]
    except (KeyError, TypeError, AttributeError):
        pass  # malformed draft: the validator reports it
    return draft


def run_pipeline(inq: InquiryIn, quotes: list[dict], client) -> PipelineResult:
    if not is_in_scope(inq):
        return PipelineResult(
            status="out_of_scope", missing=[], retrieved_ids=[], draft=None, violations=[], llm_mode=client.name,
            fallback_used=False, fallback_reason=None, attempts=0, customer_message=_DECLINE,
        )
    eff = inq if inq.services else inq.model_copy(update={"services": _infer_services(inq, quotes)})
    intake = assess(eff)
    missing = intake.missing
    retrieved = retrieve(eff, quotes) if quotes else []
    viol: list[str] = []
    draft, attempts, reason, fallback = None, 0, "", False
    for _ in range(1 if isinstance(client, MockClient) else 2):  # mock is deterministic: no retry
        attempts += 1
        try:
            draft = _apply_policy(client.generate_draft(DraftContext(eff, retrieved, missing, viol)), eff, intake)
        except Exception as e:  # client error/timeout/429: no retry, straight to mock
            reason = f"{client.name} error: {str(e) or type(e).__name__}"[:200]
            fallback = True
            break
        viol = validate(draft, eff, retrieved, missing)
        if not viol:
            break
        reason = f"validation failed twice: {viol[0]}"
    fallback = fallback or bool(viol)
    if fallback:
        draft = _apply_policy(MockClient().generate_draft(DraftContext(eff, retrieved, missing)), eff, intake)
        viol = validate(draft, eff, retrieved, missing)
        if viol:
            reason += "; draft still invalid — engineer must prepare quote manually"
            log.warning("mock fallback draft still invalid: %s", viol[0])
    return PipelineResult(
        status="needs_info" if missing else "ready_for_review", missing=missing, retrieved_ids=[r["id"] for r in retrieved],
        draft=draft, violations=viol, llm_mode=client.name, fallback_used=fallback, fallback_reason=reason if fallback else None,
        attempts=attempts, services=eff.services, customer_message=draft["customer_feedback"],
        missing_labels=intake.missing_labels, readiness=intake.readiness, assumptions=intake.assumptions,
        feedback=intake.feedback, two_phase=intake.two_phase, risk_flags=risk.flags(retrieved),
    )


_DECLINE = "Thank you for your inquiry. We specialise in engineering calculations (FEA, fatigue, steel structures, pressure vessels, vibration, thermal), so unfortunately we cannot help with this request."
THANKS = "Thank you for your inquiry. We will get back to you shortly."

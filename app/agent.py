"""Pipeline: scope -> infer -> missing -> retrieve -> draft (retry, mock fallback) -> validate."""
import logging
from dataclasses import asdict, dataclass, field

from app.catalog import SERVICES, label
from app.config import Settings
from app.llm.gemini import GeminiClient
from app.llm.mock import MockClient
from app.models import DraftContext, InquiryIn
from app.retrieval import retrieve
from app.rules import _has, is_in_scope, missing_inputs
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


def run_pipeline(inq: InquiryIn, quotes: list[dict], client) -> PipelineResult:
    if not is_in_scope(inq):
        return PipelineResult(
            status="out_of_scope", missing=[], retrieved_ids=[], draft=None, violations=[], llm_mode=client.name,
            fallback_used=False, fallback_reason=None, attempts=0, customer_message=_DECLINE[inq.language],
        )
    eff = inq if inq.services else inq.model_copy(update={"services": _infer_services(inq, quotes)})
    missing = missing_inputs(eff)
    retrieved = retrieve(eff, quotes) if quotes else []
    viol: list[str] = []
    draft, attempts, reason, fallback = None, 0, "", False
    for _ in range(1 if isinstance(client, MockClient) else 2):  # mock is deterministic: no retry
        attempts += 1
        try:
            draft = client.generate_draft(DraftContext(eff, retrieved, missing, viol))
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
        draft = MockClient().generate_draft(DraftContext(eff, retrieved, missing))
        viol = validate(draft, eff, retrieved, missing)
        if viol:
            reason += "; draft still invalid — engineer must prepare quote manually"
            log.warning("mock fallback draft still invalid: %s", viol[0])
    return PipelineResult(
        status="needs_info" if missing else "ready_for_review", missing=missing, retrieved_ids=[r["id"] for r in retrieved],
        draft=draft, violations=viol, llm_mode=client.name, fallback_used=fallback, fallback_reason=reason if fallback else None,
        attempts=attempts, services=eff.services, customer_message=draft["customer_feedback"],
        missing_labels=[label(c, inq.language) for c in missing],
    )


_DECLINE = {
    "en": "Thank you for your inquiry. We specialise in engineering calculations (FEA, fatigue, steel structures, pressure vessels, vibration, thermal), so unfortunately we cannot help with this request.",
    "de": "Vielen Dank für Ihre Anfrage. Wir sind auf Berechnungen im Ingenieurwesen spezialisiert (FEM, Ermüdung, Stahlbau, Druckbehälter, Schwingung, Thermik) und können Ihnen bei dieser Anfrage leider nicht helfen.",
}


_THANKS = {
    "en": "Thank you for your inquiry. We will get back to you shortly.",
    "de": "Vielen Dank für Ihre Anfrage. Wir melden uns in Kürze bei Ihnen.",
}


def thanks_message(lang: str) -> str:
    return _THANKS[lang]

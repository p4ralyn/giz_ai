import pytest

from app import policy
from app.intake import assess
from app.llm.gemini import build_prompt
from app.models import DraftContext
from app.validator import validate
from tests.test_validator import R


def test_amount_and_totals():
    assert policy.amount("engineer", 1.5) == 142.5
    sub, pct, total = policy.totals([142.5, 120.0], "express")
    assert (sub, pct, total) == (262.5, 0.2, round(262.5 * 1.2, 2))


def test_hours_band_multi_service():
    assert policy.hours_band(["FEA_STATIC"], R) == pytest.approx((0.7 * 20, 1.3 * 30))
    assert policy.hours_band(["FEA_STATIC", "MODAL"], R) == pytest.approx((0.7 * 32, 1.3 * 42))
    assert policy.hours_band(["BUCKLING"], R) is None


def test_prompt_rules_states_band_and_bounds():
    p = policy.prompt_rules("express")
    assert "70%" in p and "130%" in p and "0.5" in p and "80" in p
    assert '"express" surcharge: 0.2' in p


def _draft(hours):
    li = dict(task="t", service="FEA_STATIC", role="engineer", hours=hours, rate=95, amount=hours * 95,
              source_quote_ids=["HQ-2025-002"])
    return dict(internal_summary="s", customer_feedback="Thank you.",
                quote=dict(line_items=[li], subtotal=hours * 95, urgency_surcharge_pct=0.0, total=hours * 95,
                           currency="EUR", assumptions=[], exclusions=[]),
                checklist=[dict(step="Engineer review", role="senior_engineer")])


def test_prompt_matches_validator_band(make_inquiry):
    inq = make_inquiry(services=["FEA_STATIC"])
    assert policy.prompt_rules(inq.urgency) in build_prompt(DraftContext(inq, R, assess(inq)))
    hi = 30
    assert not validate(_draft(policy.BAND[1] * 0.99 * hi), DraftContext(inq, R, assess(inq)))
    assert any("plausible band" in v for v in validate(_draft(policy.BAND[1] * 1.01 * hi), DraftContext(inq, R, assess(inq))))

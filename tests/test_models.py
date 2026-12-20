from typing import get_args

import pytest
from pydantic import ValidationError

from app import catalog, models


def test_valid_inquiry_parses_and_dedupes_services(make_inquiry):
    inq = make_inquiry()
    assert inq.services == ["FEA_STATIC"] and len(inq.description) >= 60
    assert make_inquiry(services=["MODAL", "MODAL"]).services == ["MODAL"]


def test_invalid_inquiries_rejected(make_inquiry):
    cases = [("consent false", dict(consent=False)), ("consent yes", dict(consent="yes")), ("consent 1", dict(consent=1)),
             ("bad email", dict(email="not-an-email")), ("unknown service", dict(services=["WARP_DRIVE"]))]
    for cid, kw in cases:
        with pytest.raises(ValidationError):
            make_inquiry(**kw)
            pytest.fail(f"{cid}: accepted")


def test_nan_total_fails_validation(make_inquiry):
    from app.intake import assess
    from app.models import DraftContext
    from app.validator import validate

    d = {"internal_summary": "s", "customer_feedback": "f", "checklist": [],
         "quote": {"line_items": [], "subtotal": 0.0, "urgency_surcharge_pct": 0.0, "total": float("nan")}}
    assert validate(d, DraftContext(make_inquiry(), [], assess(make_inquiry())))[0].startswith("schema:")


def test_catalog_consistency():
    for svc in catalog.SERVICES.values():
        assert set(svc["required"]) <= set(catalog.INPUTS)
    assert set(get_args(models.ServiceCode)) == set(catalog.SERVICES)
    assert set(get_args(models.InputCode)) == set(catalog.INPUTS)
    assert set(get_args(models.StandardCode)) == set(catalog.STANDARDS)
    assert set(get_args(models.DeliverableCode)) == set(catalog.DELIVERABLES)
    assert set(get_args(models.Role)) == set(catalog.RATES)

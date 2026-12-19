from typing import get_args

import pytest
from pydantic import ValidationError

from app import catalog, models


def test_valid_inquiry_parses(make_inquiry):
    inq = make_inquiry()
    assert inq.services == ["FEA_STATIC"] and len(inq.description) >= 60


def test_consent_required(make_inquiry):
    with pytest.raises(ValidationError):
        make_inquiry(consent=False)


def test_bad_email_rejected(make_inquiry):
    with pytest.raises(ValidationError):
        make_inquiry(email="not-an-email")


def test_unknown_service_rejected(make_inquiry):
    with pytest.raises(ValidationError):
        make_inquiry(services=["WARP_DRIVE"])


def test_duplicate_services_deduped(make_inquiry):
    assert make_inquiry(services=["MODAL", "MODAL"]).services == ["MODAL"]


def test_every_service_required_input_is_known():
    for svc in catalog.SERVICES.values():
        assert set(svc["required"]) <= set(catalog.INPUTS)


def test_label_german():
    de = catalog.label("load_cases", "de")
    assert de and de != catalog.label("load_cases", "en")


def test_literals_match_catalog():
    assert set(get_args(models.ServiceCode)) == set(catalog.SERVICES)
    assert set(get_args(models.InputCode)) == set(catalog.INPUTS)
    assert set(get_args(models.StandardCode)) == set(catalog.STANDARDS)
    assert set(get_args(models.DeliverableCode)) == set(catalog.DELIVERABLES)
    assert set(get_args(models.Role)) == set(catalog.RATES)

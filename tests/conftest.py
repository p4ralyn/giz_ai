import pytest

from app.models import InquiryIn


@pytest.fixture
def make_inquiry():
    def _make(**overrides) -> InquiryIn:
        data = dict(
            name="Test Customer",
            email="test@example.com",
            company="Example GmbH",
            country="Germany",
            services=["FEA_STATIC"],
            standards=[],
            inputs=["cad_model", "load_cases", "material_spec", "boundary_conditions"],
            deliverables=["report"],
            urgency="standard",
            description="Static strength check of a welded bracket under two load cases.",
            consent=True,
            language="en",
        )
        data.update(overrides)
        return InquiryIn(**data)

    return _make

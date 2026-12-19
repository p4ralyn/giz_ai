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
            load_case_bucket="1_2",
            deliverable_level="standard",
        )
        data.update(overrides)
        return InquiryIn(**data)

    return _make


@pytest.fixture
def api(tmp_path):
    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.main import create_app

    return TestClient(create_app(Settings(llm_mode="mock", db_path=str(tmp_path / "t.db"), rate_limit_per_min=1000, admin_token="demo-admin")))

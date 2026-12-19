from dataclasses import asdict

from fastapi import APIRouter, Request

from app.intake import assess
from app.models import IntakeDraft

router = APIRouter()


@router.post("/api/intake/validate")
def validate(draft: IntakeDraft, request: Request):
    s = request.app.state
    s.throttle("validate:" + (request.client.host if request.client else "?"), 60)
    return asdict(assess(draft))

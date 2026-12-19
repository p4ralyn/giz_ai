from fastapi import APIRouter, Request

from app.advisor import suggest
from app.models import IntakeDraft

router = APIRouter()


@router.post("/api/advisor")
def advisor(draft: IntakeDraft, request: Request):
    s = request.app.state
    s.throttle(request.client.host if request.client else "?", s.settings.rate_limit_per_min)
    return {"suggestions": suggest(draft, s.quotes)}

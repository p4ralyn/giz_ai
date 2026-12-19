from fastapi import APIRouter, Request

from app.advisor import suggest
from app.models import IntakeDraft

router = APIRouter()


@router.post("/api/advisor")
def advisor(draft: IntakeDraft, request: Request):
    s = request.app.state
    s.throttle("advisor:" + (request.client.host if request.client else "?"), 60)
    return {"suggestions": suggest(draft, s.quotes)}

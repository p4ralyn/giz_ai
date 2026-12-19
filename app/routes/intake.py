import base64
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app import extract
from app.intake import assess
from app.models import IntakeDraft
from app.rules import infer_services, is_in_scope

router = APIRouter()


@router.post("/api/intake/validate")
def validate(draft: IntakeDraft, request: Request):
    s = request.app.state
    s.throttle("validate:" + (request.client.host if request.client else "?"), 60)
    if draft.services or not is_in_scope(draft):  # same gate as submit
        return asdict(assess(draft))
    # readiness as submit stores it (inferred services), but still ask the customer to tick one
    out = asdict(assess(draft.model_copy(update={"services": infer_services(draft, s.quotes)})))
    out["feedback"] = [f for f in assess(draft).feedback if f["field"] == "services"] + out["feedback"]
    return out


class ParseText(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    current: IntakeDraft = IntakeDraft()


class ParseDrawing(BaseModel):
    filename: str = Field(default="", max_length=200)
    mime: str
    data_b64: str
    current: IntakeDraft = IntakeDraft()


_MAGIC = {"application/pdf": b"%PDF", "image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8\xff"}
MAX_DRAWING = 5_500_000  # decoded; base64 inflates 4/3 so this fits the 8 MB body cap


def _respond(request: Request, current: IntakeDraft, fields: dict, hints: list[str], source: str):
    cur = current.model_dump()
    state, prov = extract.merge(cur, fields, cur["provenance"], source)
    return {"state": state, "provenance": prov, "hints": hints, "llm": request.app.state.client.name}


@router.post("/api/intake/parse-text")
def parse_text(body: ParseText, request: Request):
    s = request.app.state
    s.throttle("parse:" + (request.client.host if request.client else "?"), 30)
    fields, hints = extract.from_text(body.text, s.client, bool(body.current.services))
    return _respond(request, body.current, fields, hints, "nl_text")


@router.post("/api/intake/parse-drawing")
def parse_drawing(body: ParseDrawing, request: Request):
    s = request.app.state
    s.throttle("drawing:" + (request.client.host if request.client else "?"), 6)
    if body.mime not in _MAGIC:
        raise HTTPException(400, "Unsupported file type")
    if len(body.data_b64) > MAX_DRAWING * 4 // 3 + 4:
        raise HTTPException(413, "File too large")
    try:
        data = base64.b64decode(body.data_b64, validate=True)
    except ValueError:
        raise HTTPException(400, "Invalid file data")
    if len(data) > MAX_DRAWING:
        raise HTTPException(413, "File too large")
    if not data.startswith(_MAGIC[body.mime]):
        raise HTTPException(400, "File content does not match its type")
    fields, hints = extract.from_drawing(data, body.mime, s.client)
    return _respond(request, body.current, fields, hints, "vision_drawing")

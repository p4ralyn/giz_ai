import base64
import binascii
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app import ingest
from app.db import add_quotes, load_quotes

router = APIRouter()


def _admin(request: Request, x_admin_token: str = Header(default="")):
    request.app.state.admin(request, x_admin_token)  # main's admin check (token + lockout)


class ImportIn(BaseModel):
    format: Literal["json", "csv", "pdf"]
    content: str = Field(max_length=8_000_000)  # text, or base64 for pdf


@router.post("/api/admin/quotes/import", dependencies=[Depends(_admin)])
def import_quotes(body: ImportIn, request: Request):
    s = request.app.state
    s.throttle("import:" + (request.client.host if request.client else "?"), s.settings.rate_limit_per_min)
    if body.format == "pdf":
        try:
            raw = base64.b64decode(body.content, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(400, "content must be base64")
        quotes, errors = ingest.from_pdf(raw, s.client, {q["id"] for q in s.quotes})
    else:
        quotes, errors = (ingest.from_json if body.format == "json" else ingest.from_csv)(body.content)
    uniq = {q.id: q.model_dump() for q in quotes}  # duplicate ids in one batch: last wins
    with s.db_lock:
        replaced = len(uniq.keys() & {q["id"] for q in s.quotes})
        n = add_quotes(s.conn, list(uniq.values())) if uniq else 0
        s.quotes = load_quotes(s.conn)
    return {"imported": n, "replaced": replaced, "errors": errors}

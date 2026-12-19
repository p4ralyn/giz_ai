import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import asdict
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from app.agent import customer_message, get_client, run_pipeline
from app.catalog import DELIVERABLES, INPUTS, SERVICES, STANDARDS, label
from app.config import Settings, load_settings
from app.db import connect, get_inquiry, init_db, list_inquiries, load_quotes, save_inquiry
from app.models import InquiryIn, InquiryResponse

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
MAX_BODY = 20_000
URGENCY = [
    {"code": "standard", "en": "Standard (about 4 weeks)", "de": "Standard (ca. 4 Wochen)"},
    {"code": "express", "en": "Express (within 2 weeks)", "de": "Express (innerhalb 2 Wochen)"},
    {"code": "urgent", "en": "Urgent (within 1 week)", "de": "Dringend (innerhalb 1 Woche)"},
]
THANKS = {
    "en": "Thank you for your inquiry. We will get back to you shortly.",
    "de": "Vielen Dank für Ihre Anfrage. Wir melden uns in Kürze bei Ihnen.",
}


def _coded(table: dict) -> list[dict]:
    return [{"code": c, "en": v["en"], "de": v["de"]} for c, v in table.items()]


def create_app(settings: Settings | None = None, client=None) -> FastAPI:
    settings = settings or load_settings()
    client = client or get_client(settings)
    conn = connect(settings.db_path)
    init_db(conn)
    quotes = load_quotes(conn)
    db_lock = threading.Lock()
    hits: dict[str, deque] = defaultdict(deque)  # ponytail: in-memory, single-process ceiling

    app = FastAPI(title="Engineering Inquiry Tool")
    app.state.settings, app.state.client, app.state.conn = settings, client, conn
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins.split(","),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Admin-Token"],
    )

    @app.middleware("http")
    async def guards(request: Request, call_next):
        if int(request.headers.get("content-length") or 0) > MAX_BODY:
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
        resp = await call_next(request)
        if resp.headers.get("content-type", "").startswith("text/html"):
            resp.headers["X-Content-Type-Options"] = "nosniff"
            resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    def admin(x_admin_token: str = Header(default="")):
        if not secrets.compare_digest(x_admin_token.encode(), settings.admin_token.encode()):
            raise HTTPException(401, "Unauthorized")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "llm_mode": client.name}

    @app.get("/api/catalog")
    def catalog():
        return {
            "services": _coded(SERVICES),
            "inputs": _coded(INPUTS),
            "standards": [{"code": c, "label": v} for c, v in STANDARDS.items()],
            "deliverables": _coded(DELIVERABLES),
            "urgency": URGENCY,
        }

    @app.post("/api/inquiries", response_model=InquiryResponse)
    def create_inquiry(inq: InquiryIn, request: Request):
        if inq.website.strip():  # honeypot: ack, store nothing
            return InquiryResponse(inquiry_id=0, status="ready_for_review", customer_message=THANKS[inq.language], missing_inputs=[])
        q, now = hits[request.client.host if request.client else "?"], time.monotonic()
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= settings.rate_limit_per_min:
            raise HTTPException(429, "Too many requests")
        q.append(now)
        try:
            result = run_pipeline(inq, quotes, client)
            with db_lock:
                iid = save_inquiry(conn, inq.model_dump(), result.status, asdict(result), result.llm_mode, result.fallback_used)
            msg = customer_message(result, inq.language)
        except Exception:
            log.exception("inquiry pipeline failed")
            raise HTTPException(503, "Service temporarily unavailable, please try again")
        return InquiryResponse(
            inquiry_id=iid,
            status=result.status,
            customer_message=msg,
            missing_inputs=[label(c, inq.language) for c in result.missing],
        )

    @app.get("/api/inquiries", dependencies=[Depends(admin)])
    def inquiries():
        with db_lock:
            return list_inquiries(conn)

    @app.get("/api/inquiries/{iid}", dependencies=[Depends(admin)])
    def inquiry(iid: int):
        with db_lock:
            row = get_inquiry(conn, iid)
        if row is None:
            raise HTTPException(404, "Not found")
        return row

    @app.get("/api/historical-quotes", dependencies=[Depends(admin)])
    def historical():
        return quotes

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/demo")

    for route, f, mt in [("/widget.js", "widget.js", "application/javascript"), ("/embed", "embed.html", None),
                         ("/demo", "demo.html", None), ("/review", "review.html", None)]:
        app.get(route, include_in_schema=False)(lambda f=f, mt=mt: FileResponse(STATIC / f, media_type=mt))

    return app


app = create_app()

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
SEC_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
ADMIN_MAX_FAILS = 5
URGENCY = [
    {"code": "standard", "en": "Standard (about 4 weeks)", "de": "Standard (ca. 4 Wochen)"},
    {"code": "express", "en": "Express (within 2 weeks)", "de": "Express (innerhalb 2 Wochen)"},
    {"code": "urgent", "en": "Urgent (within 1 week)", "de": "Dringend (innerhalb 1 Woche)"},
]
THANKS = {
    "en": "Thank you for your inquiry. We will get back to you shortly.",
    "de": "Vielen Dank für Ihre Anfrage. Wir melden uns in Kürze bei Ihnen.",
}


class _TooLarge(BaseException):  # not Exception: FastAPI turns body-read Exceptions into 400
    pass


class SizeGuard:
    """Pure ASGI: reject bodies > MAX_BODY by Content-Length and by counting streamed (chunked) bytes."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        code = None
        try:
            cl = dict(scope["headers"]).get(b"content-length")
            if cl is not None and int(cl) > MAX_BODY:
                code = 413
        except ValueError:
            code = 400
        started, seen = False, 0

        async def counting_receive():
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > MAX_BODY:
                    raise _TooLarge
            return msg

        async def tracking_send(msg):
            nonlocal started
            started = started or msg["type"] == "http.response.start"
            await send(msg)

        if code is None:
            try:
                return await self.app(scope, counting_receive, tracking_send)
            except _TooLarge:
                if started:
                    raise
                code = 413
        detail = "Request too large" if code == 413 else "Invalid Content-Length"
        await JSONResponse({"detail": detail}, status_code=code)(scope, receive, send)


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
    app.add_middleware(SizeGuard)
    app.add_middleware(  # added last = outermost, so 400/413 responses still carry CORS headers
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Admin-Token"],
    )

    if settings.admin_token == "demo-admin":
        log.warning("ADMIN_TOKEN is the default 'demo-admin'; set ADMIN_TOKEN")

    def throttle(key: str, limit: int, add: bool = True):
        now = time.monotonic()
        for k in [k for k, d in hits.items() if d and now - d[-1] > 60]:  # evict idle clients
            del hits[k]
        q = hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(429, "Too many requests")
        if add:
            q.append(now)
        elif not q:
            del hits[key]

    def admin(request: Request, x_admin_token: str = Header(default="")):
        key = "admin:" + (request.client.host if request.client else "?")
        throttle(key, ADMIN_MAX_FAILS, add=False)
        if not secrets.compare_digest(x_admin_token.encode(), settings.admin_token.encode()):
            hits[key].append(time.monotonic())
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
        throttle(request.client.host if request.client else "?", settings.rate_limit_per_min)
        if inq.website.strip():  # honeypot: ack, store nothing
            return InquiryResponse(inquiry_id=0, status="ready_for_review", customer_message=THANKS[inq.language], missing_inputs=[])
        try:
            result = run_pipeline(inq, quotes, client)
            msg = customer_message(result, inq.language)
            with db_lock:
                iid = save_inquiry(conn, inq.model_dump(), result.status, {**asdict(result), "customer_message": msg}, result.llm_mode, result.fallback_used)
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
        app.get(route, include_in_schema=False)(lambda f=f, mt=mt: FileResponse(STATIC / f, media_type=mt, headers=SEC_HEADERS | ({"Content-Security-Policy": "frame-ancestors 'none'"} if f == "review.html" else {})))

    return app


app = create_app()

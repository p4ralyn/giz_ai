import dataclasses
import logging
import secrets
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

from app.agent import THANKS, get_client, run_pipeline
from app.catalog import DELIVERABLES, FIELDS, INPUTS, SERVICES, STANDARDS, label
from app.config import Settings, load_settings
from app.db import connect, get_inquiry, init_db, list_inquiries, load_quotes, save_inquiry
from app.models import InquiryIn, InquiryResponse
from app.routes import advisor, ingest, intake

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
MAX_BODY = 20_000
BIG_BODY = 8_000_000
BODY_CAPS = {"/api/intake/parse-drawing": BIG_BODY, "/api/admin/quotes/import": BIG_BODY}
SEC_HEADERS = {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
ADMIN_MAX_FAILS = 5
URGENCY = [
    {"code": "standard", "label": "Standard (about 4 weeks)"},
    {"code": "express", "label": "Express (within 2 weeks)"},
    {"code": "urgent", "label": "Urgent (within 1 week)"},
]

class _TooLarge(BaseException):  # not Exception: FastAPI turns body-read Exceptions into 400
    pass


class SizeGuard:
    """Pure ASGI: reject bodies > the per-path cap (MAX_BODY by default) by Content-Length and by counting streamed (chunked) bytes."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        code, cap = None, MAX_BODY
        if scope["path"] in BODY_CAPS:  # big cap only for authenticated admin imports; drawing upload is public
            st = scope["app"].state
            if scope["path"] != "/api/admin/quotes/import":
                cap = BODY_CAPS[scope["path"]]
                if scope["path"] == "/api/intake/parse-drawing":  # refuse floods before reading up to 8 MB
                    try:
                        st.throttle("drawing:" + (scope["client"][0] if scope.get("client") else "?"), 6, add=False)
                    except HTTPException:
                        return await JSONResponse({"detail": "Too many requests"}, status_code=429)(scope, receive, send)
            else:
                host = scope["client"][0] if scope.get("client") else "?"
                if st.admin_locked(host):  # locked out: refuse before reading the body
                    return await JSONResponse({"detail": "Too many requests"}, status_code=429)(scope, receive, send)
                if secrets.compare_digest(dict(scope["headers"]).get(b"x-admin-token", b""), st.settings.admin_token.encode()):
                    cap = BODY_CAPS[scope["path"]]
                else:
                    st.admin_fail(host)
                    scope["admin_counted"] = True  # the admin dependency must not count this failure twice
        try:
            cl = dict(scope["headers"]).get(b"content-length")
            if cl is not None and int(cl) > cap:
                code = 413
        except ValueError:
            code = 400
        started, seen = False, 0

        async def counting_receive():
            nonlocal seen
            msg = await receive()
            if msg["type"] == "http.request":
                seen += len(msg.get("body", b""))
                if seen > cap:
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
    return [{"code": c, "label": label(c)} for c in table]


def create_app(settings: Settings | None = None, client=None) -> FastAPI:
    settings = settings or load_settings()
    if not settings.admin_token:
        settings = dataclasses.replace(settings, admin_token=secrets.token_urlsafe(16))
        log.warning("ADMIN_TOKEN not set — generated one-time token for /review: %s", settings.admin_token)
    client = client or get_client(settings)
    conn = connect(settings.db_path)
    init_db(conn)
    quotes = load_quotes(conn)
    db_lock = threading.Lock()
    hits: dict[str, deque] = defaultdict(deque)  # ponytail: in-memory, single-process ceiling
    lock = threading.Lock()  # sync handlers run in a threadpool

    app = FastAPI(title="Engineering Inquiry Tool")
    app.state.settings, app.state.client, app.state.conn, app.state.quotes = settings, client, conn, quotes
    app.state.db_lock = db_lock
    app.add_middleware(SizeGuard)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_, exc: RequestValidationError):  # drop input/ctx: NaN there is not JSON-serialisable
        return JSONResponse({"detail": [{k: e[k] for k in ("type", "loc", "msg") if k in e} for e in exc.errors()]}, status_code=422)

    app.add_middleware(  # added last = outermost, so 400/413 responses still carry CORS headers
        CORSMiddleware,
        allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Admin-Token"],
    )

    def throttle(key: str, limit: int, add: bool = True):
        now = time.monotonic()
        with lock:
            for k in [k for k, d in hits.items() if d and now - d[-1] > 60]:  # evict idle clients
                hits.pop(k, None)
            q = hits[key]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= limit:
                raise HTTPException(429, "Too many requests")
            if add:
                q.append(now)
            elif not q:
                hits.pop(key, None)

    def admin_fail(host: str):
        with lock:
            hits["admin:" + host].append(time.monotonic())

    def admin_locked(host: str) -> bool:
        try:
            throttle("admin:" + host, ADMIN_MAX_FAILS, add=False)
        except HTTPException:
            return True
        return False

    def admin(request: Request, x_admin_token: str = Header(default="")):
        host = request.client.host if request.client else "?"
        if admin_locked(host):
            raise HTTPException(429, "Too many requests")
        if not secrets.compare_digest(x_admin_token.encode(), settings.admin_token.encode()):
            if not request.scope.get("admin_counted"):
                admin_fail(host)
            raise HTTPException(401, "Unauthorized")

    app.state.throttle, app.state.admin = throttle, admin
    app.state.admin_fail, app.state.admin_locked = admin_fail, admin_locked
    for r in (intake.router, advisor.router, ingest.router):
        app.include_router(r)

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
            "fields": [{"code": c, **{k: f[k] for k in ("label", "pillar", "kind", "options", "services", "unit") if k in f}}
                       for c, f in FIELDS.items()],
        }

    @app.post("/api/inquiries", response_model=InquiryResponse)
    def create_inquiry(inq: InquiryIn, request: Request):
        throttle(request.client.host if request.client else "?", settings.rate_limit_per_min)
        if inq.website.strip():  # honeypot: ack, store nothing
            return InquiryResponse(inquiry_id=0, status="ready_for_review", customer_message=THANKS, missing_inputs=[])
        try:
            result = run_pipeline(inq, app.state.quotes, client)
            with db_lock:
                iid = save_inquiry(conn, inq.model_dump(), result.status, result.record(), result.llm_mode, result.fallback_used)
        except Exception:
            log.exception("inquiry pipeline failed")
            raise HTTPException(503, "Service temporarily unavailable, please try again")
        return InquiryResponse(
            inquiry_id=iid,
            status=result.status,
            customer_message=result.customer_message,
            missing_inputs=result.missing_labels,
            readiness=result.readiness,
            assumptions=result.assumptions,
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
        return app.state.quotes

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/demo")

    for route, f, mt in [("/widget.js", "widget.js", "application/javascript"), ("/embed", "embed.html", None),
                         ("/demo", "demo.html", None), ("/review", "review.html", None)]:
        app.get(route, include_in_schema=False)(lambda f=f, mt=mt: FileResponse(STATIC / f, media_type=mt, headers=SEC_HEADERS | ({"Content-Security-Policy": "frame-ancestors 'none'"} if f == "review.html" else {})))

    return app


from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from urllib.parse import urlsplit
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from app.auth import (
    LoginRequired,
    get_optional_user,
    purge_old_sessions,
    require_user,
    seed_admin,
    seed_demo_user,
)
from app.config import BASE_DIR, settings
from app.database import Base, SessionLocal, engine, get_db
from app.models import ChatMessage, ChatSession, DocumentCheck, User
from app.migrations import ensure_schema
from app.routers import admin_router, auth_router, chat_router, checker_router
from app.services.guideline_service import bootstrap_builtin_guidelines
from app.services.format_profile_service import bootstrap_default_profile
from app.services.doc_checker_service import SCORE_RULES, doc_checker_service, score_breakdown
from app.services.rag_service import rag_service
from app.templating import templates


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Buat tabel baru, lalu tambah kolom baru pada tabel lama (database versi sebelumnya tetap dipakai)
    Base.metadata.create_all(bind=engine)
    applied = ensure_schema(engine)
    if applied:
        print(f"[Migrasi] Skema diperbarui: {', '.join(applied)}")
    db = SessionLocal()
    try:
        bootstrap_builtin_guidelines(db)
        bootstrap_default_profile(db)
        seed_demo_user(db)
        seed_admin(db)
        purge_old_sessions(db)
        rag_service.load_knowledge_base(db=db)
        doc_checker_service.load_dictionaries()
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Lulusin: Sistem Cerdas Berbasis Web Menggunakan Chatbot RAG dan "
        "Automatic Document Quality Checker untuk Pendukung Administrasi "
        "Magang dan Tugas Akhir di IBI Kwik Kian Gie"
    ),
    version="3.0.0",
    lifespan=lifespan,
)

@app.exception_handler(LoginRequired)
async def login_required_handler(request: Request, exc: LoginRequired):
    """Sesi tidak ada/kedaluwarsa: arahkan ke /login (HTMX memakai HX-Redirect agar tidak
    menyisipkan halaman login ke dalam area hasil/obrolan)."""
    if request.headers.get("HX-Request"):
        resp = Response(status_code=200)
        resp.headers["HX-Redirect"] = "/login"
        return resp
    return RedirectResponse(url="/login", status_code=303)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Galat HTTP: halaman HTML untuk navigasi biasa, JSON ringkas untuk HTMX/API."""
    detail = exc.detail if isinstance(exc.detail, str) else "Terjadi kesalahan."
    wants_html = "text/html" in request.headers.get("accept", "") and not request.headers.get("HX-Request")
    if wants_html and exc.status_code in (403, 404):
        return templates.TemplateResponse(
            request=request, name="error.html", status_code=exc.status_code,
            context={"status_code": exc.status_code, "detail": detail, "app_name": settings.APP_NAME,
                     "user": None, "active_nav": ""},
        )
    return JSONResponse({"detail": detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))


def _trusted_origin_hosts() -> set:
    return {urlsplit(o.strip()).netloc.lower() or o.strip().lower()
            for o in settings.TRUSTED_ORIGINS.split(",") if o.strip()}


@app.middleware("http")
async def csrf_origin_check(request: Request, call_next):
    """Tolak POST/PUT/DELETE lintas-situs: bila header Origin ada, host-nya harus sama dengan host aplikasi."""
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        origin = request.headers.get("origin")
        if origin and origin != "null":
            host = urlsplit(origin).netloc.lower()
            allowed = {request.headers.get("host", "").lower()} | _trusted_origin_hosts()
            if host not in allowed:
                return JSONResponse({"detail": "Permintaan ditolak (asal tidak dikenali)."}, status_code=403)
        elif origin == "null":
            return JSONResponse({"detail": "Permintaan ditolak (asal tidak dikenali)."}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith(("/api/", "/checker/")) or request.url.path in ("/dashboard", "/chatbot", "/checker") or request.url.path.startswith("/admin"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.mount("/static", StaticFiles(directory=str(BASE_DIR / "app" / "static")), name="static")

# Daftarkan seluruh router
app.include_router(auth_router.router)
app.include_router(chat_router.router)
app.include_router(checker_router.router)
app.include_router(admin_router.router)


@app.get("/", response_class=HTMLResponse)
async def root(user=Depends(get_optional_user)):
    if user:
        return RedirectResponse(url="/dashboard", status_code=303)
    return RedirectResponse(url="/login", status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    total_chats = (
        db.query(ChatMessage)
        .join(ChatSession, ChatMessage.session_id == ChatSession.id)
        .filter(ChatSession.user_id == user.id, ChatMessage.sender == "user")
        .count()
    )
    total_checks = db.query(DocumentCheck).filter(DocumentCheck.user_id == user.id).count()
    recent_checks = (
        db.query(DocumentCheck)
        .filter(DocumentCheck.user_id == user.id)
        .order_by(DocumentCheck.checked_at.desc())
        .limit(5)
        .all()
    )
    recent_sessions = (
        db.query(ChatSession)
        .filter(ChatSession.user_id == user.id)
        .order_by(ChatSession.updated_at.desc())
        .limit(5)
        .all()
    )
    avg_score = 0.0
    if recent_checks:
        avg_score = round(sum(c.compliance_score for c in recent_checks) / len(recent_checks), 1)

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "user": user,
            "active_nav": "dashboard",
            "app_name": settings.APP_NAME,
            "total_chats": total_chats,
            "total_checks": total_checks,
            "avg_score": avg_score,
            "recent_checks": recent_checks,
            "recent_sessions": recent_sessions,
            "active_guidelines": len(rag_service.active_sources()),
        },
    )


PROVIDER_LABELS = {"gemini": "Google Gemini", "openai": "layanan AI yang kompatibel dengan OpenAI", "ollama": "Ollama (di server sendiri)"}


@app.get("/cara-kerja", response_class=HTMLResponse)
async def cara_kerja(request: Request, user=Depends(get_optional_user)):
    """Penjelasan metode untuk pengguna; terbuka tanpa login karena ditautkan dari halaman masuk."""
    provider = (settings.LLM_PROVIDER or "").lower()
    ready = {"gemini": bool(settings.GEMINI_API_KEY), "openai": bool(settings.OPENAI_API_KEY)}.get(provider, True)
    return templates.TemplateResponse(
        request=request,
        name="cara_kerja.html",
        context={
            "user": user,
            "active_nav": "",
            "app_name": settings.APP_NAME,
            "sources": rag_service.active_sources(),
            "chunk_count": len(rag_service.chunks),
            "provider_label": PROVIDER_LABELS.get(provider if ready else "", "kutipan langsung, tanpa model bahasa"),
            "kbbi_thousands": round(len(doc_checker_service.kbbi_lemmas) / 1000),
            # Diambil dari aturan yang dipakai pemeriksa, sehingga penjelasannya tidak bisa berbeda
            "score_parts": score_breakdown({key: 0 for key, *_ in SCORE_RULES}),
        },
    )


@app.get("/health")
async def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "knowledge_chunks_loaded": len(rag_service.chunks),
    }

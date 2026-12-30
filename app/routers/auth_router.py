from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Form, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.auth import (
    clear_session_cookie,
    demo_email,
    demo_login_visible,
    get_optional_user,
    hash_password,
    login_lock_remaining,
    register_login_failure,
    reset_login_failures,
    revoke_session_by_cookie,
    start_session,
    verify_password,
)
from app.config import BASE_DIR, settings
from app.database import get_db
from app.models import User
from app.auth import ROLE_LABELS, SELF_REGISTER_ROLES
from app.schemas import (
    PROGRAM_STUDI_OPTIONS,
    LoginSchema,
    RegisterSchema,
    allowed_domain_label,
    allowed_email_domains,
)

router = APIRouter(tags=["Authentication"])
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

FIELD_LABELS = {
    "full_name": "Nama lengkap",
    "nim": "NIM",
    "program_studi": "Program studi",
    "email": "Email",
    "role": "Peran",
    "password": "Kata sandi",
}


def friendly_validation_message(exc: ValidationError) -> str:
    """Menerjemahkan pesan galat Pydantic (bahasa Inggris) menjadi pesan berbahasa Indonesia."""
    err = exc.errors()[0]
    field = FIELD_LABELS.get(str(err.get("loc", [""])[-1]), "Isian")
    etype = err.get("type", "")
    ctx = err.get("ctx") or {}
    if etype == "string_too_short":
        return f"{field} minimal {ctx.get('min_length')} karakter."
    if etype == "string_too_long":
        return f"{field} maksimal {ctx.get('max_length')} karakter."
    if etype in ("missing", "string_type"):
        return f"{field} wajib diisi."
    return str(err.get("msg", "Isian tidak valid.")).replace("Value error, ", "")


def _alert(request: Request, message: str, status: str = "error"):
    return templates.TemplateResponse(
        request=request,
        name="partials/auth_alert.html",
        context={"status": status, "message": message},
        status_code=200,
    )


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _login_redirect(request: Request, user: User, db: Session) -> Response:
    # Jika request dari HTMX, gunakan header HX-Redirect agar langsung berpindah ke Dashboard
    if request.headers.get("HX-Request"):
        resp = Response(status_code=200)
        resp.headers["HX-Redirect"] = "/dashboard"
    else:
        resp = RedirectResponse(url="/dashboard", status_code=303)
    start_session(db, resp, user, request)
    return resp


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, user=Depends(get_optional_user), db: Session = Depends(get_db)):
    if user:
        return RedirectResponse(url="/dashboard", status_code=303)
    domains = allowed_email_domains()
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "app_name": settings.APP_NAME,
            "allowed_domain": domains[0] if domains else "kwikkiangie.ac.id",
            "allowed_domain_label": allowed_domain_label(),
            "program_studi_options": PROGRAM_STUDI_OPTIONS,
            "role_options": [(r, ROLE_LABELS[r]) for r in SELF_REGISTER_ROLES],
            "show_demo": demo_login_visible(db),
            "demo_email": demo_email(),
            "demo_password": settings.DEMO_USER_PASSWORD,
            "mode": "login",
        },
    )


@router.post("/api/auth/login", response_class=HTMLResponse)
async def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        payload = LoginSchema(email=email, password=password)
    except ValidationError as exc:
        return _alert(request, friendly_validation_message(exc))

    ip = _client_ip(request)
    wait_s = login_lock_remaining(ip, payload.email)
    if wait_s > 0:
        return _alert(
            request,
            f"Terlalu banyak percobaan login gagal. Coba lagi dalam {max(1, wait_s // 60)} menit.",
        )

    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        register_login_failure(ip, payload.email)
        return _alert(request, "Email kampus atau kata sandi salah. Pastikan akun Anda sudah terdaftar.")
    if not user.is_active:
        return _alert(request, "Akun Anda dinonaktifkan. Silakan hubungi admin/BAAK.")

    reset_login_failures(ip, payload.email)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    return _login_redirect(request, user, db)


@router.post("/api/auth/register", response_class=HTMLResponse)
async def register_submit(
    request: Request,
    full_name: str = Form(...),
    nim: str = Form(...),
    program_studi: str = Form("Teknik Informatika"),
    role: str = Form("mahasiswa"),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    try:
        payload = RegisterSchema(
            full_name=full_name,
            nim=nim,
            program_studi=program_studi,
            role=role,
            email=email,
            password=password,
        )
    except ValidationError as exc:
        return _alert(request, friendly_validation_message(exc))

    if db.query(User).filter(User.email == payload.email).first():
        return _alert(request, "Email kampus tersebut sudah terdaftar. Silakan masuk melalui tab Login.")

    if db.query(User).filter(User.nim == payload.nim).first():
        return _alert(request, "NIM tersebut sudah terdaftar pada akun lain.")

    now = datetime.now(timezone.utc)
    new_user = User(
        email=payload.email,
        full_name=payload.full_name,
        nim=payload.nim,
        program_studi=payload.program_studi,
        role=payload.role,
        password_hash=hash_password(payload.password),
        is_active=True,
        created_at=now,
        last_login_at=now,
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        # Dua pendaftaran bersamaan dengan email/NIM yang sama
        db.rollback()
        return _alert(request, "Email atau NIM tersebut sudah terdaftar. Silakan masuk melalui tab Login.")
    db.refresh(new_user)
    return _login_redirect(request, new_user, db)


@router.post("/logout")
@router.get("/logout")
async def logout(request: Request, db: Session = Depends(get_db)):
    revoke_session_by_cookie(db, request, "logout")  # sesi benar-benar dicabut di server
    resp = RedirectResponse(url="/login", status_code=303)
    clear_session_cookie(resp)
    return resp

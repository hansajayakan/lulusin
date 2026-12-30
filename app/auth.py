import hashlib
import hmac
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from fastapi import Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import User, UserSession
from app.schemas import is_campus_email

SESSION_COOKIE_NAME = "lulusin_session"
ROLES = ("mahasiswa", "dosen", "staf", "admin")
ROLE_LABELS = {"mahasiswa": "Mahasiswa", "dosen": "Dosen", "staf": "Staf", "admin": "Admin"}
SELF_REGISTER_ROLES = ("mahasiswa", "dosen", "staf")  # 'admin' tidak pernah bisa dipilih saat registrasi
SESSION_MAX_AGE = 60 * 60 * 12  # 12 jam

serializer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="lulusin-session-v2")


DEMO_NIM = "DEMO-0001"
OLD_DEMO_PASSWORD = "Password123!"  # pernah tampil di halaman login dan README


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256$200000${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, iterations, salt, hex_digest = stored_hash.split("$")
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations)
        )
        return hmac.compare_digest(dk.hex(), hex_digest)
    except Exception:
        return False


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def start_session(db: Session, response: Response, user: User, request: Request) -> UserSession:
    """Membuat sesi di server (tabel user_sessions) lalu memasang cookie bertanda tangan berisi id sesi."""
    token_id = secrets.token_urlsafe(32)
    now = _utcnow()
    row = UserSession(
        token_id=token_id,
        user_id=user.id,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(seconds=SESSION_MAX_AGE),
        ip_address=(request.client.host if request.client else None),
        user_agent=(request.headers.get("user-agent") or "")[:255] or None,
    )
    db.add(row)
    db.commit()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=serializer.dumps({"sid": token_id}),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,  # aktifkan via COOKIE_SECURE=true saat deploy HTTPS
        path="/",
    )
    return row


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )


def _session_id_from_cookie(request: Request) -> Optional[str]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    try:
        return serializer.loads(token, max_age=SESSION_MAX_AGE).get("sid")
    except (BadSignature, SignatureExpired):
        return None


def revoke_session_by_cookie(db: Session, request: Request, reason: str = "logout") -> None:
    sid = _session_id_from_cookie(request)
    if not sid:
        return
    row = db.query(UserSession).filter(UserSession.token_id == sid, UserSession.revoked_at.is_(None)).first()
    if row:
        row.revoked_at = _utcnow()
        row.revoked_reason = reason
        db.commit()


def revoke_user_sessions(db: Session, user_id: int, reason: str = "admin") -> int:
    """Mencabut seluruh sesi aktif milik satu akun. Mengembalikan jumlah sesi yang dicabut."""
    n = (
        db.query(UserSession)
        .filter(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .update({UserSession.revoked_at: _utcnow(), UserSession.revoked_reason: reason}, synchronize_session=False)
    )
    db.commit()
    return n


def purge_old_sessions(db: Session, keep_days: int = 7) -> None:
    cutoff = _utcnow() - timedelta(days=keep_days)
    db.query(UserSession).filter(UserSession.expires_at < cutoff).delete(synchronize_session=False)
    db.commit()


class LoginRequired(Exception):
    """Dilempar saat halaman/endpoint butuh login. Ditangani di main.py (redirect ke /login)."""


# ---------------------------------------------------------------------------
# Pembatas percobaan login (mencegah brute force kata sandi)
# ---------------------------------------------------------------------------
_login_failures: Dict[str, List[float]] = {}
_login_lock = threading.Lock()


def _attempt_key(ip: str, email: str) -> str:
    return f"{ip}|{(email or '').strip().lower()}"


def login_lock_remaining(ip: str, email: str) -> int:
    """Sisa detik penguncian (0 jika boleh mencoba login)."""
    window = settings.LOGIN_LOCK_MINUTES * 60
    now = time.time()
    with _login_lock:
        fails = [t for t in _login_failures.get(_attempt_key(ip, email), []) if now - t < window]
        _login_failures[_attempt_key(ip, email)] = fails
        if len(fails) >= settings.LOGIN_MAX_ATTEMPTS:
            return int(window - (now - fails[0])) + 1
    return 0


def register_login_failure(ip: str, email: str) -> None:
    with _login_lock:
        _login_failures.setdefault(_attempt_key(ip, email), []).append(time.time())


def reset_login_failures(ip: str, email: str) -> None:
    with _login_lock:
        _login_failures.pop(_attempt_key(ip, email), None)


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    sid = _session_id_from_cookie(request)
    if not sid:
        return None
    now = _utcnow()
    row = (
        db.query(UserSession)
        .filter(
            UserSession.token_id == sid,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
        .first()
    )
    if not row:
        return None
    user = db.query(User).filter(User.id == row.user_id, User.is_active.is_(True)).first()
    if not user or not is_campus_email(user.email):
        return None
    # Catat aktivitas terakhir (dibatasi 1x per menit agar tidak menulis ke database di setiap request)
    last = row.last_seen_at
    if last is None or (now - (last if last.tzinfo else last.replace(tzinfo=timezone.utc))).total_seconds() > 60:
        row.last_seen_at = now
        db.commit()
    request.state.session_row_id = row.id
    return user


def require_user(user: Optional[User] = Depends(get_optional_user)) -> User:
    if not user:
        raise LoginRequired()
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Halaman ini hanya untuk Admin.")
    return user


def seed_admin(db: Session) -> None:
    """Bootstrap Admin dari .env (ADMIN_EMAIL / ADMIN_PASSWORD). Lihat .env.example."""
    email = (settings.ADMIN_EMAIL or "").strip().lower()
    if not email:
        if db.query(User).filter(User.role == "admin").count() == 0:
            print("[PERINGATAN] Belum ada akun Admin. Isi ADMIN_EMAIL (dan ADMIN_PASSWORD bila akunnya belum terdaftar) di .env.")
        return
    if not is_campus_email(email):
        print(f"[PERINGATAN] ADMIN_EMAIL '{email}' bukan email kampus yang diizinkan; diabaikan.")
        return
    if email == demo_email():
        print("[PERINGATAN] ADMIN_EMAIL tidak boleh memakai akun demo; diabaikan.")
        return
    user = db.query(User).filter(User.email == email).first()
    if user:
        if any(verify_password(p, user.password_hash) for p in {OLD_DEMO_PASSWORD, settings.DEMO_USER_PASSWORD} if p):
            print(f"[PERINGATAN] Akun Admin {email} masih memakai kata sandi demo yang diketahui umum. "
                  f"Segera ganti: python scripts/create_admin.py {email} --reset-password")
        if user.role != "admin" or not user.is_active:
            user.role, user.is_active = "admin", True
            db.commit()
            print(f"[Admin] Akun {email} dijadikan Admin.")
        return
    if not settings.ADMIN_PASSWORD:
        print(f"[PERINGATAN] Akun {email} belum terdaftar dan ADMIN_PASSWORD kosong; Admin tidak dibuat.")
        return
    db.add(User(
        email=email, full_name="Administrator Lulusin", nim="ADMIN-" + secrets.token_hex(3).upper(),
        program_studi="Teknik Informatika", role="admin",
        password_hash=hash_password(settings.ADMIN_PASSWORD), is_active=True,
        created_at=_utcnow(),
    ))
    db.commit()
    print(f"[Admin] Akun Admin {email} dibuat.")


def demo_email() -> str:
    primary = settings.ALLOWED_EMAIL_DOMAIN.split(",")[0].strip().lstrip("@")
    return f"demo@{primary}"


def demo_user(db: Session) -> Optional[User]:
    return db.query(User).filter(User.email == demo_email(), User.nim == DEMO_NIM).first()


def demo_login_visible(db: Session) -> bool:
    """Kredensial demo hanya tampil bila akunnya benar-benar bisa dipakai dan bukan akun berhak lebih."""
    if not (settings.SEED_DEMO_USER and settings.DEMO_USER_PASSWORD):
        return False
    user = demo_user(db)
    return bool(user and user.is_active and user.role == "mahasiswa")


def seed_demo_user(db: Session) -> None:
    """Menyiapkan akun demo fiktif bila diaktifkan; bila tidak, akun demo yang pernah dibuat ditutup."""
    user = demo_user(db)
    enabled = settings.SEED_DEMO_USER and bool(settings.DEMO_USER_PASSWORD)
    if settings.SEED_DEMO_USER and not enabled:
        print("[PERINGATAN] SEED_DEMO_USER aktif tetapi DEMO_USER_PASSWORD kosong; akun demo tidak dibuka.")
    if not enabled:
        if user and user.is_active:
            user.is_active = False
            db.commit()
            revoke_user_sessions(db, user.id, "akun_dinonaktifkan")
            print("[Demo] Akun demo dinonaktifkan.")
        return
    if user is None:
        if db.query(User).filter((User.email == demo_email()) | (User.nim == DEMO_NIM)).first():
            print("[PERINGATAN] Email atau NIM akun demo sudah dipakai akun lain; akun demo tidak dibuat.")
            return
        user = User(email=demo_email(), full_name="Mahasiswa Demo", nim=DEMO_NIM,
                    program_studi="Teknik Informatika", password_hash="", created_at=_utcnow())
        db.add(user)
    # Sandi demo diketahui umum, jadi akun ini selalu dikembalikan menjadi mahasiswa biasa
    user.role, user.is_active = "mahasiswa", True
    if not user.password_hash or not verify_password(settings.DEMO_USER_PASSWORD, user.password_hash):
        user.password_hash = hash_password(settings.DEMO_USER_PASSWORD)
    db.commit()

"""Panel Admin: dashboard, Manajemen Pedoman, Manajemen Akun & Sesi, Jejak Audit."""
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.schemas import PROGRAM_STUDI_OPTIONS
from app.auth import ROLE_LABELS, ROLES, require_admin, revoke_user_sessions
from app.config import settings
from app.database import get_db
from app.models import (
    AdminAuditLog,
    ChatMessage,
    ChatSession,
    DocumentCheck,
    FormatProfile,
    GuidelineDocument,
    KnowledgeChunk,
    User,
    UserSession,
)
from app.services import format_profile_service as fps
from app.services import guideline_service
from app.services.guideline_service import GuidelineError
from app.services.rag_service import rag_service
from app.services.revision_view_service import standard_figure
from app.templating import templates

router = APIRouter(prefix="/admin", tags=["Admin"])

PAGE_SIZE = 25


# ----------------------------------------------------------------------------- helpers
def _render(request: Request, name: str, admin: User, **ctx) -> HTMLResponse:
    ctx.update({
        "user": admin,
        "active_nav": "admin",
        "app_name": settings.APP_NAME,
        "role_labels": ROLE_LABELS,
        "ok": request.query_params.get("ok"),
        "err": request.query_params.get("err"),
    })
    return templates.TemplateResponse(request=request, name=name, context=ctx)


def _confirm(request: Request, admin: User, tab: str, name: str, back: str, error: str | None = None, **ctx) -> HTMLResponse:
    """Halaman konfirmasi tindakan berisiko. Dirender server agar tetap menjaga walau JavaScript mati."""
    return _render(request, f"admin/confirm_{name}.html", admin, admin_tab=tab, back_url=back,
                   confirm_error=error, **ctx)


def _phrase_matches(typed: str, expected: str) -> bool:
    return " ".join(typed.split()).casefold() == " ".join(expected.split()).casefold()


def _safe_next(next_url: Optional[str], default: str) -> str:
    """Hanya izinkan redirect ke path internal /admin (cegah open redirect)."""
    if next_url and next_url.startswith("/admin") and "//" not in next_url and "\\" not in next_url:
        return next_url
    return default


def _back(next_url: Optional[str], default: str, ok: str | None = None, err: str | None = None) -> RedirectResponse:
    """Redirect (303) ke halaman asal dengan pesan hasil; filter/halaman di URL dipertahankan."""
    parts = urlsplit(_safe_next(next_url, default))
    params = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in ("ok", "err")]
    if ok:
        params.append(("ok", ok))
    if err:
        params.append(("err", err))
    return RedirectResponse(url=urlunsplit(("", "", parts.path, urlencode(params), "")), status_code=303)


def _audit(db: Session, request: Request, admin: User, action: str, target: str = "", detail: str = "") -> None:
    db.add(AdminAuditLog(
        admin_id=admin.id,
        admin_email=admin.email,
        action=action,
        target=(target or "")[:200],
        detail=detail or None,
        ip_address=request.client.host if request.client else None,
        created_at=datetime.now(timezone.utc),
    ))
    db.commit()


def _active_session_counts(db: Session) -> dict:
    now = datetime.now(timezone.utc)
    rows = (
        db.query(UserSession.user_id, func.count(UserSession.id))
        .filter(UserSession.revoked_at.is_(None), UserSession.expires_at > now)
        .group_by(UserSession.user_id)
        .all()
    )
    return {uid: n for uid, n in rows}


def _active_admin_count(db: Session) -> int:
    return db.query(User).filter(User.role == "admin", User.is_active.is_(True)).count()


# ----------------------------------------------------------------------------- dashboard
@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def admin_dashboard(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    role_counts = dict(db.query(User.role, func.count(User.id)).group_by(User.role).all())
    inactive_users = db.query(User).filter(User.is_active.is_(False)).count()
    active_sessions = (
        db.query(UserSession).filter(UserSession.revoked_at.is_(None), UserSession.expires_at > now).count()
    )
    guideline_rows = (
        db.query(GuidelineDocument.category, GuidelineDocument.status, func.count(GuidelineDocument.id))
        .group_by(GuidelineDocument.category, GuidelineDocument.status)
        .all()
    )
    guide = {(c, s): n for c, s, n in guideline_rows}
    chunk_active = dict(
        db.query(KnowledgeChunk.category, func.count(KnowledgeChunk.id))
        .filter(KnowledgeChunk.is_active.is_(True))
        .group_by(KnowledgeChunk.category)
        .all()
    )
    stats = {
        "users_total": sum(role_counts.values()),
        "role_counts": role_counts,
        "inactive_users": inactive_users,
        "active_sessions": active_sessions,
        "checks_total": db.query(DocumentCheck).count(),
        "checks_week": db.query(DocumentCheck).filter(DocumentCheck.checked_at >= week_ago).count(),
        "chats_total": db.query(ChatMessage).filter(ChatMessage.sender == "user").count(),
        "chats_week": db.query(ChatMessage)
        .filter(ChatMessage.sender == "user", ChatMessage.created_at >= week_ago)
        .count(),
        "avg_score": round(db.query(func.avg(DocumentCheck.compliance_score)).scalar() or 0.0, 1),
    }
    warnings = [
        f"Tidak ada pedoman {cat} yang aktif: Chatbot tidak punya acuan untuk kategori ini."
        for cat in ("magang", "skripsi")
        if not chunk_active.get(cat)
    ]
    recent_logs = db.query(AdminAuditLog).order_by(AdminAuditLog.id.desc()).limit(8).all()
    return _render(
        request, "admin/dashboard.html", admin,
        admin_tab="dashboard", stats=stats, guide=guide, chunk_active=chunk_active,
        warnings=warnings, recent_logs=recent_logs,
    )


# ----------------------------------------------------------------------------- pedoman
@router.get("/guidelines", response_class=HTMLResponse)
async def guidelines_page(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    docs = (
        db.query(GuidelineDocument)
        .order_by(GuidelineDocument.status.asc(), GuidelineDocument.category, GuidelineDocument.uploaded_at.desc())
        .all()
    )
    return _render(request, "admin/guidelines.html", admin, admin_tab="guidelines", docs=docs,
                   max_mb=settings.MAX_GUIDELINE_UPLOAD_MB)


@router.post("/guidelines/upload")
async def guideline_upload(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(""),
    category: str = Form(...),
    version_label: str = Form(""),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    back = "/admin/guidelines"
    filename = (file.filename or "").replace("\\", "/").split("/")[-1]
    if not filename.lower().endswith(".pdf"):
        return _back(None, back, err="Berkas harus berformat PDF (.pdf).")
    limit = settings.MAX_GUIDELINE_UPLOAD_MB * 1024 * 1024
    parts, size = [], 0
    while True:
        block = await file.read(1024 * 1024)
        if not block:
            break
        size += len(block)
        if size > limit:
            return _back(None, back, err=f"Ukuran PDF melebihi batas {settings.MAX_GUIDELINE_UPLOAD_MB} MB.")
        parts.append(block)
    if size == 0:
        return _back(None, back, err="Berkas yang diunggah kosong.")
    raw = b"".join(parts)
    final_title = title.strip() or filename.rsplit(".", 1)[0].replace("_", " ").strip()
    try:
        doc = await run_in_threadpool(
            guideline_service.create_guideline_from_pdf, db, raw,
            title=final_title, category=category, version_label=version_label,
            original_filename=filename, uploaded_by_id=admin.id,
        )
    except GuidelineError as exc:
        return _back(None, back, err=str(exc))
    await rag_service.reload_async()
    await rag_service.ensure_dense_embeddings()  # tidak pernah melempar galat; jatuh ke TF-IDF bila API tidak tersedia
    _audit(db, request, admin, "pedoman.unggah", f"#{doc.id} {doc.title}",
           f"kategori={doc.category}; {doc.page_count} halaman; {doc.chunk_count} potongan; {filename}")
    return _back(None, back, ok=f"Pedoman '{doc.title}' berhasil diunggah ({doc.page_count} halaman, {doc.chunk_count} potongan teks) dan langsung aktif di Chatbot.")


@router.post("/guidelines/{guideline_id}/archive")
async def guideline_archive(guideline_id: int, request: Request, admin: User = Depends(require_admin),
                            db: Session = Depends(get_db)):
    doc = db.get(GuidelineDocument, guideline_id)
    if not doc:
        return _back(None, "/admin/guidelines", err="Pedoman tidak ditemukan.")
    guideline_service.set_status(db, doc, "archived")
    await rag_service.reload_async()
    _audit(db, request, admin, "pedoman.arsip", f"#{doc.id} {doc.title}")
    return _back(None, "/admin/guidelines", ok=f"Pedoman '{doc.title}' diarsipkan dan tidak lagi dipakai Chatbot.")


@router.post("/guidelines/{guideline_id}/restore")
async def guideline_restore(guideline_id: int, request: Request, admin: User = Depends(require_admin),
                            db: Session = Depends(get_db)):
    doc = db.get(GuidelineDocument, guideline_id)
    if not doc:
        return _back(None, "/admin/guidelines", err="Pedoman tidak ditemukan.")
    guideline_service.set_status(db, doc, "active")
    await rag_service.reload_async()
    await rag_service.ensure_dense_embeddings()
    _audit(db, request, admin, "pedoman.aktifkan", f"#{doc.id} {doc.title}")
    return _back(None, "/admin/guidelines", ok=f"Pedoman '{doc.title}' diaktifkan kembali.")


@router.post("/guidelines/{guideline_id}/delete")
async def guideline_delete(guideline_id: int, request: Request, admin: User = Depends(require_admin),
                           db: Session = Depends(get_db)):
    doc = db.get(GuidelineDocument, guideline_id)
    if not doc:
        return _back(None, "/admin/guidelines", err="Pedoman tidak ditemukan.")
    title = doc.title
    try:
        guideline_service.delete_guideline(db, doc)
    except GuidelineError as exc:
        return _back(None, "/admin/guidelines", err=str(exc))
    _audit(db, request, admin, "pedoman.hapus", f"#{guideline_id} {title}")
    return _back(None, "/admin/guidelines", ok=f"Pedoman '{title}' dihapus permanen.")


# ----------------------------------------------------------------------------- akun
@router.get("/users", response_class=HTMLResponse)
async def users_page(
    request: Request,
    q: str = "",
    role: str = "",
    status: str = "",
    page: int = 1,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(User)
    q = q.strip()
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(or_(func.lower(User.email).like(like), func.lower(User.full_name).like(like),
                                 func.lower(User.nim).like(like)))
    if role in ROLES:
        query = query.filter(User.role == role)
    if status == "aktif":
        query = query.filter(User.is_active.is_(True))
    elif status == "nonaktif":
        query = query.filter(User.is_active.is_(False))
    total = query.count()
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(max(1, page), pages)
    users = query.order_by(User.created_at.desc(), User.id.desc()).offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).all()
    return _render(
        request, "admin/users.html", admin, admin_tab="users", users=users, total=total, page=page, pages=pages,
        q=q, f_role=role, f_status=status, roles=ROLES, session_counts=_active_session_counts(db),
        current_url=str(request.url.path) + (("?" + request.url.query) if request.url.query else ""),
    )


def _get_target(db: Session, user_id: int) -> Optional[User]:
    return db.get(User, user_id)


@router.post("/users/{user_id}/deactivate")
async def user_deactivate(user_id: int, request: Request, next: str = Form(""),
                          admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = _get_target(db, user_id)
    if not target:
        return _back(next, "/admin/users", err="Akun tidak ditemukan.")
    if target.id == admin.id:
        return _back(next, "/admin/users", err="Anda tidak dapat menonaktifkan akun Anda sendiri.")
    if target.role == "admin" and _active_admin_count(db) <= 1:
        return _back(next, "/admin/users", err="Tidak dapat menonaktifkan satu-satunya Admin aktif.")
    target.is_active = False
    db.commit()
    n = revoke_user_sessions(db, target.id, "akun_dinonaktifkan")
    _audit(db, request, admin, "akun.nonaktifkan", target.email, f"{n} sesi dicabut")
    return _back(next, "/admin/users", ok=f"Akun {target.email} dinonaktifkan ({n} sesi login dicabut).")


@router.post("/users/{user_id}/activate")
async def user_activate(user_id: int, request: Request, next: str = Form(""),
                        admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = _get_target(db, user_id)
    if not target:
        return _back(next, "/admin/users", err="Akun tidak ditemukan.")
    target.is_active = True
    db.commit()
    _audit(db, request, admin, "akun.aktifkan", target.email)
    return _back(next, "/admin/users", ok=f"Akun {target.email} diaktifkan kembali.")


@router.post("/users/{user_id}/revoke-sessions")
async def user_revoke_sessions(user_id: int, request: Request, next: str = Form(""),
                               admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = _get_target(db, user_id)
    if not target:
        return _back(next, "/admin/users", err="Akun tidak ditemukan.")
    n = revoke_user_sessions(db, target.id, "admin")
    _audit(db, request, admin, "sesi.cabut_akun", target.email, f"{n} sesi dicabut")
    note = " (termasuk sesi Anda saat ini)" if target.id == admin.id and n else ""
    return _back(next, "/admin/users", ok=f"{n} sesi login milik {target.email} dicabut{note}.")


@router.post("/users/{user_id}/role")
async def user_set_role(user_id: int, request: Request, role: str = Form(...), next: str = Form(""),
                        confirm: str = Form(""), from_role: str = Form(""),
                        admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = _get_target(db, user_id)
    if not target:
        return _back(next, "/admin/users", err="Akun tidak ditemukan.")
    if role not in ROLES:
        return _back(next, "/admin/users", err="Peran tidak valid.")
    if target.role == role:
        return _back(next, "/admin/users", ok="Peran tidak berubah.")
    if target.id == admin.id:
        return _back(next, "/admin/users", err="Anda tidak dapat mengubah peran akun Anda sendiri.")
    if target.role == "admin" and role != "admin" and _active_admin_count(db) <= 1:
        return _back(next, "/admin/users", err="Tidak dapat menurunkan satu-satunya Admin aktif.")
    old = target.role
    # Memberi atau mencabut hak Admin harus dikonfirmasi; from_role menolak halaman yang sudah basi
    if "admin" in (old, role) and (confirm != "ya" or from_role != old):
        stale = "Peran akun ini berubah sejak halaman dibuka. Periksa lagi sebelum melanjutkan." if confirm == "ya" else None
        return _confirm(request, admin, "users", "role", _safe_next(next, "/admin/users"), stale,
                        target=target, new_role=role)
    target.role = role
    db.commit()
    _audit(db, request, admin, "akun.ubah_peran", target.email, f"{old} -> {role}")
    return _back(next, "/admin/users", ok=f"Peran {target.email} diubah: {ROLE_LABELS.get(old, old)} → {ROLE_LABELS[role]}.")


def _user_data_counts(db: Session, user_ids: List[int]) -> dict:
    """Data yang ikut hilang bila akun-akun ini dihapus."""
    return {
        "chats": db.query(ChatSession).filter(ChatSession.user_id.in_(user_ids)).count(),
        "checks": db.query(DocumentCheck).filter(DocumentCheck.user_id.in_(user_ids)).count(),
    }


def _delete_user(db: Session, target: User) -> None:
    # Pada SQLite, FK 'SET NULL' tidak otomatis; lepaskan referensi secara eksplisit
    db.query(GuidelineDocument).filter(GuidelineDocument.uploaded_by_id == target.id).update(
        {GuidelineDocument.uploaded_by_id: None}, synchronize_session=False)
    db.query(AdminAuditLog).filter(AdminAuditLog.admin_id == target.id).update(
        {AdminAuditLog.admin_id: None}, synchronize_session=False)
    db.delete(target)  # riwayat chat, hasil pemeriksaan dokumen, dan sesi ikut terhapus (cascade)


@router.post("/users/{user_id}/delete")
async def user_delete(user_id: int, request: Request, next: str = Form(""), confirm_text: Optional[str] = Form(None),
                      admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    target = _get_target(db, user_id)
    if not target:
        return _back(next, "/admin/users", err="Akun tidak ditemukan.")
    if target.id == admin.id:
        return _back(next, "/admin/users", err="Anda tidak dapat menghapus akun Anda sendiri.")
    if target.role == "admin":
        return _back(next, "/admin/users", err="Akun Admin tidak dapat dihapus. Turunkan perannya lebih dulu.")
    email, nim = target.email, target.nim
    if confirm_text is None or not _phrase_matches(confirm_text, nim):
        error = None if confirm_text is None else "NIM/NIDN yang diketik belum cocok. Akun belum dihapus."
        return _confirm(request, admin, "users", "delete", _safe_next(next, "/admin/users"), error,
                        targets=[target], skipped=[], counts=_user_data_counts(db, [target.id]), phrase=nim,
                        action_url=f"/admin/users/{target.id}/delete", single=target)
    _delete_user(db, target)
    db.commit()
    _audit(db, request, admin, "akun.hapus", email, f"NIM/NIDN {nim}; seluruh riwayat chat & pemeriksaan ikut terhapus")
    return _back(next, "/admin/users", ok=f"Akun {email} beserta seluruh datanya dihapus.")


@router.post("/users/bulk-delete")
async def users_bulk_delete(request: Request, ids: List[int] = Form(default=[]), next: str = Form(""),
                            confirm_text: Optional[str] = Form(None),
                            admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if not ids:
        return _back(next, "/admin/users", err="Belum ada akun yang dipilih.")
    targets = db.query(User).filter(User.id.in_(ids)).order_by(User.full_name, User.id).all()
    deletable = [u for u in targets if u.role == "mahasiswa" and u.id != admin.id]
    skipped = len(targets) - len(deletable)
    if not deletable:
        return _back(next, "/admin/users", err="Tidak ada akun Mahasiswa yang bisa dihapus dari pilihan Anda.")
    phrase = f"HAPUS {len(deletable)}"  # jumlah ikut diketik, jadi daftar yang berubah harus diperiksa ulang
    if confirm_text is None or not _phrase_matches(confirm_text, phrase):
        error = None if confirm_text is None else f"Teks yang diketik belum cocok dengan {phrase}. Belum ada akun yang dihapus."
        return _confirm(request, admin, "users", "delete", _safe_next(next, "/admin/users"), error,
                        targets=deletable, skipped=[u for u in targets if u not in deletable],
                        counts=_user_data_counts(db, [u.id for u in deletable]), phrase=phrase,
                        action_url="/admin/users/bulk-delete", single=None)
    emails = [u.email for u in deletable]
    for u in deletable:
        _delete_user(db, u)
    db.commit()
    _audit(db, request, admin, "akun.hapus_massal", f"{len(emails)} akun mahasiswa", ", ".join(emails)[:2000])
    msg = f"{len(deletable)} akun mahasiswa dihapus."
    if skipped:
        msg += f" {skipped} akun dilewati (hanya akun Mahasiswa yang dapat dihapus massal)."
    return _back(next, "/admin/users", ok=msg)


# ----------------------------------------------------------------------------- sesi aktif
@router.get("/sessions", response_class=HTMLResponse)
async def sessions_page(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rows = (
        db.query(UserSession, User)
        .join(User, User.id == UserSession.user_id)
        .filter(UserSession.revoked_at.is_(None), UserSession.expires_at > now)
        .order_by(UserSession.last_seen_at.desc())
        .limit(200)
        .all()
    )
    return _render(request, "admin/sessions.html", admin, admin_tab="sessions", rows=rows,
                   my_session_id=getattr(request.state, "session_row_id", None))


@router.post("/sessions/{session_id}/revoke")
async def session_revoke(session_id: int, request: Request, admin: User = Depends(require_admin),
                         db: Session = Depends(get_db)):
    row = db.get(UserSession, session_id)
    if not row or row.revoked_at is not None:
        return _back(None, "/admin/sessions", err="Sesi tidak ditemukan atau sudah dicabut.")
    row.revoked_at = datetime.now(timezone.utc)
    row.revoked_reason = "admin"
    db.commit()
    owner = db.get(User, row.user_id)
    _audit(db, request, admin, "sesi.cabut", owner.email if owner else f"user#{row.user_id}", f"sesi #{row.id}")
    return _back(None, "/admin/sessions", ok="Sesi login dicabut.")


# ----------------------------------------------------------------------------- audit
@router.get("/audit", response_class=HTMLResponse)
async def audit_page(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    logs = db.query(AdminAuditLog).order_by(AdminAuditLog.id.desc()).limit(200).all()
    return _render(request, "admin/audit.html", admin, admin_tab="audit", logs=logs)


# ----------------------------------------------------------------------------- standar format per jurusan
def _formats_view(request: Request, admin: User, db: Session, editing: Optional[FormatProfile],
                  form: Optional[dict] = None, errors: Optional[dict] = None) -> HTMLResponse:
    profiles = db.query(FormatProfile).order_by(FormatProfile.is_default.desc(), FormatProfile.name).all()
    usage = dict(
        db.query(DocumentCheck.profile_id, func.count(DocumentCheck.id))
        .filter(DocumentCheck.profile_id.isnot(None)).group_by(DocumentCheck.profile_id).all()
    )
    response = _render(request, "admin/formats.html", admin, admin_tab="formats", profiles=profiles, usage=usage,
                       editing=editing, prodi_options=PROGRAM_STUDI_OPTIONS, number_fields=fps.NUMBER_FIELDS,
                       form=form or fps.form_values(editing), errors=errors or {},
                       # Angka awal gambar; JavaScript menggantinya dengan isian formulir
                       preview_page=standard_figure({"left": 3, "right": 2.5, "top": 2.5, "bottom": 2.5}))
    if errors:
        response.status_code = 422
    return response


@router.get("/formats", response_class=HTMLResponse)
async def formats_page(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    edit_id = request.query_params.get("edit")
    editing = db.get(FormatProfile, int(edit_id)) if edit_id and edit_id.isdigit() else None
    return _formats_view(request, admin, db, editing)


@router.post("/formats/save")
async def format_save(
    request: Request,
    profile_id: Optional[int] = Form(None),
    name: str = Form(""), program_studi: str = Form(""), description: str = Form(""),
    # Angka diterima sebagai teks agar isian yang salah kembali ke formulir, bukan menjadi galat 422 mentah
    margin_left_cm: str = Form(""), margin_right_cm: str = Form(""),
    margin_top_cm: str = Form(""), margin_bottom_cm: str = Form(""),
    tolerance_cm: str = Form(""), font_size_pt: str = Form(""), line_spacing: str = Form(""),
    fonts_skripsi: str = Form(""), fonts_magang: str = Form(""),
    admin: User = Depends(require_admin), db: Session = Depends(get_db),
):
    back = "/admin/formats"
    form = {
        "name": name, "program_studi": program_studi, "description": description,
        "margin_left_cm": margin_left_cm, "margin_right_cm": margin_right_cm,
        "margin_top_cm": margin_top_cm, "margin_bottom_cm": margin_bottom_cm,
        "tolerance_cm": tolerance_cm, "font_size_pt": font_size_pt, "line_spacing": line_spacing,
        "fonts_skripsi": fonts_skripsi, "fonts_magang": fonts_magang,
    }
    prof = db.get(FormatProfile, profile_id) if profile_id else None
    errors, vals = {}, {}
    try:
        vals = fps.validate_and_clean(form)
    except fps.ProfileError as exc:
        errors = dict(exc.errors)
    if "name" not in errors and fps.name_taken(db, name.strip(), prof.id if prof else None):
        errors["name"] = f"Nama '{name.strip()}' sudah dipakai standar lain."
    if profile_id and not prof:
        errors["profile"] = "Standar yang Anda ubah sudah dihapus. Tekan Tambah standar untuk menyimpannya sebagai standar baru."
    if errors:
        return _formats_view(request, admin, db, prof, form, errors)

    if prof:
        for k, v in vals.items():
            setattr(prof, k, v)
        db.commit()
        _audit(db, request, admin, "format.ubah", f"#{prof.id} {prof.name}")
        return _back(None, back, ok=f"Standar '{prof.name}' diperbarui.")

    prof = FormatProfile(**vals, is_default=False, is_active=True)
    db.add(prof)
    db.commit()
    _audit(db, request, admin, "format.tambah", f"#{prof.id} {prof.name}")
    return _back(None, back, ok=f"Standar '{prof.name}' ditambahkan.")


@router.post("/formats/{profile_id}/default")
async def format_make_default(profile_id: int, request: Request, confirm: str = Form(""), state: str = Form(""),
                              admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    prof = db.get(FormatProfile, profile_id)
    if not prof:
        return _back(None, "/admin/formats", err="Standar tidak ditemukan.")
    if prof.is_default:
        return _back(None, "/admin/formats", ok=f"'{prof.name}' sudah menjadi standar default.")
    if not prof.is_active:
        return _back(None, "/admin/formats", err="Aktifkan standar ini lebih dulu sebelum menjadikannya default.")
    change = fps.default_change(db, prof)
    if confirm != "ya" or state != change["state"]:
        stale = "Data standar berubah sejak halaman dibuka. Periksa lagi sebelum melanjutkan." if confirm == "ya" else None
        return _confirm(request, admin, "formats", "default", "/admin/formats", stale, change=change)
    old_name = change["old"].name if change["old"] else "-"
    diff = "; ".join(f"{r['label']}: {r['old']} -> {r['new']}" for r in change["rows"] if r["changed"])
    fps.set_default(db, prof)
    _audit(db, request, admin, "format.jadikan_default", f"#{prof.id} {prof.name}",
           f"sebelumnya {old_name}; {diff or 'nilai standar sama'}")
    return _back(None, "/admin/formats", ok=f"'{prof.name}' menjadi standar default, menggantikan '{old_name}'.")


@router.post("/formats/{profile_id}/toggle")
async def format_toggle(profile_id: int, request: Request, admin: User = Depends(require_admin),
                        db: Session = Depends(get_db)):
    prof = db.get(FormatProfile, profile_id)
    if not prof:
        return _back(None, "/admin/formats", err="Standar tidak ditemukan.")
    if prof.is_active and prof.is_default:
        return _back(None, "/admin/formats", err="Standar default tidak dapat dinonaktifkan. Jadikan standar lain default lebih dulu.")
    prof.is_active = not prof.is_active
    db.commit()
    _audit(db, request, admin, "format.aktifkan" if prof.is_active else "format.nonaktifkan", f"#{prof.id} {prof.name}")
    return _back(None, "/admin/formats", ok=f"Standar '{prof.name}' {'diaktifkan' if prof.is_active else 'dinonaktifkan'}.")


@router.post("/formats/{profile_id}/delete")
async def format_delete(profile_id: int, request: Request, admin: User = Depends(require_admin),
                        db: Session = Depends(get_db)):
    prof = db.get(FormatProfile, profile_id)
    if not prof:
        return _back(None, "/admin/formats", err="Standar tidak ditemukan.")
    if prof.is_default:
        return _back(None, "/admin/formats", err="Standar default tidak dapat dihapus.")
    name = prof.name
    # Pada SQLite, FK 'SET NULL' tidak otomatis; nama profil tetap tersimpan di riwayat (profile_name)
    db.query(DocumentCheck).filter(DocumentCheck.profile_id == prof.id).update(
        {DocumentCheck.profile_id: None}, synchronize_session=False)
    db.delete(prof)
    db.commit()
    _audit(db, request, admin, "format.hapus", f"#{profile_id} {name}")
    return _back(None, "/admin/formats", ok=f"Standar '{name}' dihapus.")

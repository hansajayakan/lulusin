import csv
import html
import io
import json
import zipfile
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.auth import require_user
from app.config import BASE_DIR, settings
from app.database import get_db
from app.models import CheckIssue, DocumentCheck, FormatProfile, User
from app.services import format_profile_service as fps
from app.services.doc_checker_service import doc_checker_service

router = APIRouter(tags=["Automatic Document Quality Checker"])
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

MAX_UPLOAD_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_UNCOMPRESSED_BYTES = 250 * 1024 * 1024  # proteksi "zip bomb" (.docx adalah arsip ZIP)


def _error_box(message_html: str) -> HTMLResponse:
    return HTMLResponse(
        '<div class="p-4 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm">'
        f"{message_html}</div>"
    )


def _validate_docx_container(raw_bytes: bytes) -> str | None:
    """Memastikan berkas benar-benar .docx (ZIP berisi word/document.xml) & tidak berupa zip bomb."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names:
                return "Berkas bukan dokumen Word (.docx) yang valid."
            total = sum(info.file_size for info in zf.infolist())
            if total > MAX_UNCOMPRESSED_BYTES:
                return "Isi dokumen terlalu besar untuk dipindai."
    except zipfile.BadZipFile:
        return ("Berkas tidak dapat dibuka sebagai .docx. Pastikan file tidak rusak, tidak "
                "terproteksi kata sandi, dan bukan file .doc lama yang diganti namanya.")
    return None


def _csv_safe(value) -> str:
    """Mencegah CSV/Formula Injection saat file dibuka di Excel (sel diawali =, +, -, @)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


@router.get("/checker", response_class=HTMLResponse)
async def checker_page(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    history = (
        db.query(DocumentCheck)
        .filter(DocumentCheck.user_id == user.id)
        .order_by(DocumentCheck.checked_at.desc())
        .limit(10)
        .all()
    )
    profiles = fps.active_profiles(db)
    selected = fps.profile_for_prodi(db, user.program_studi)
    return templates.TemplateResponse(
        request=request,
        name="checker.html",
        context={
            "user": user,
            "active_nav": "checker",
            "app_name": settings.APP_NAME,
            "history": history,
            "profiles": profiles,
            "selected_profile": selected,
        },
    )


@router.get("/api/checker/profile/{profile_id}", response_class=HTMLResponse)
async def profile_summary(
    request: Request, profile_id: int,
    user: User = Depends(require_user), db: Session = Depends(get_db),
):
    """Ringkasan standar profil (dimuat HTMX saat mahasiswa mengganti pilihan jurusan)."""
    prof = db.get(FormatProfile, profile_id)
    if not prof or not prof.is_active:
        raise HTTPException(status_code=404, detail="Profil standar tidak ditemukan.")
    return templates.TemplateResponse(
        request=request, name="partials/checker_standard.html", context={"p": prof},
    )


@router.post("/api/checker/analyze", response_class=HTMLResponse)
async def analyze_document(
    request: Request,
    file: UploadFile = File(...),
    doc_type: str = Form("skripsi"),
    profile_id: int | None = Form(None),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    filename = (file.filename or "dokumen.docx").replace("\\", "/").split("/")[-1][:255]
    if not filename.lower().endswith(".docx"):
        return _error_box(
            "<strong>Format tidak didukung:</strong> Harap unggah dokumen Microsoft Word berformat <code>.docx</code>."
        )
    doc_type = doc_type if doc_type in ("magang", "skripsi") else "skripsi"

    # Baca bertahap agar berkas raksasa tidak dimuat penuh ke memori sebelum dicek ukurannya
    chunks = []
    size = 0
    while True:
        block = await file.read(1024 * 1024)
        if not block:
            break
        size += len(block)
        if size > MAX_UPLOAD_SIZE_BYTES:
            return _error_box("Ukuran berkas melebihi batas maksimal 15 MB.")
        chunks.append(block)
    raw_bytes = b"".join(chunks)
    if size == 0:
        return _error_box("Berkas yang diunggah kosong.")

    container_error = _validate_docx_container(raw_bytes)
    if container_error:
        return _error_box(f"<strong>Dokumen tidak valid:</strong> {html.escape(container_error)}")

    profile = fps.resolve_profile(db, profile_id, user.program_studi)
    standard = fps.to_standard(profile) if profile else fps.config_standard()

    try:
        # Parsing XML bersifat CPU-bound: jalankan di threadpool agar server tetap responsif
        report = await run_in_threadpool(
            doc_checker_service.analyze_docx, raw_bytes, filename, doc_type, standard
        )
    except Exception as exc:
        return _error_box(
            "<strong>Gagal membedah XML dokumen:</strong> Pastikan file .docx tidak rusak atau "
            f"terproteksi password. ({html.escape(type(exc).__name__)}: {html.escape(str(exc)[:200])})"
        )

    # Simpan riwayat hasil pengecekan ke PostgreSQL
    check_row = DocumentCheck(
        user_id=user.id,
        filename=report["filename"],
        doc_type=report["doc_type"],
        total_paragraphs=report["total_paragraphs"],
        total_words=report["total_words"],
        total_issues=report["total_issues"],
        layout_issues=report["layout_issues"],
        font_spacing_issues=report["font_spacing_issues"],
        typo_issues=report["typo_issues"],
        italic_issues=report["italic_issues"],
        compliance_score=report["compliance_score"],
        profile_id=profile.id if profile else None,
        profile_name=standard.name,
        summary_json=json.dumps(
            {"default_font": report["default_font"], "sections": report["sections"]},
            ensure_ascii=False,
        ),
        checked_at=datetime.now(timezone.utc),
    )
    db.add(check_row)
    db.commit()
    db.refresh(check_row)

    for item in report["issues"]:
        db.add(
            CheckIssue(
                check_id=check_row.id,
                category=item["category"],
                severity=item["severity"],
                location=item["location"],
                found_value=item["found_value"],
                expected_standard=item["expected_standard"],
                suggestion=item["suggestion"],
                context_snippet=item.get("context_snippet", ""),
            )
        )
    db.commit()

    history = (
        db.query(DocumentCheck)
        .filter(DocumentCheck.user_id == user.id)
        .order_by(DocumentCheck.checked_at.desc())
        .limit(10)
        .all()
    )
    return templates.TemplateResponse(
        request=request,
        name="partials/checker_result.html",
        context={
            "check_id": check_row.id,
            "report": report,
            "history": history,
        },
    )


@router.get("/api/checker/result/{check_id}", response_class=HTMLResponse)
async def load_previous_check(
    request: Request,
    check_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    check_row = (
        db.query(DocumentCheck)
        .filter(DocumentCheck.id == check_id, DocumentCheck.user_id == user.id)
        .first()
    )
    if not check_row:
        raise HTTPException(status_code=404, detail="Riwayat pemeriksaan tidak ditemukan.")

    summary = json.loads(check_row.summary_json) if check_row.summary_json else {}
    report = {
        "filename": check_row.filename,
        "doc_type": check_row.doc_type,
        "profile_name": check_row.profile_name,
        "total_paragraphs": check_row.total_paragraphs,
        "total_words": check_row.total_words,
        "total_issues": check_row.total_issues,
        "layout_issues": check_row.layout_issues,
        "font_spacing_issues": check_row.font_spacing_issues,
        "typo_issues": check_row.typo_issues,
        "italic_issues": check_row.italic_issues,
        "compliance_score": check_row.compliance_score,
        "default_font": summary.get("default_font", "N/A"),
        "sections": summary.get("sections", []),
        "issues": [
            {
                "category": i.category,
                "severity": i.severity,
                "location": i.location,
                "found_value": i.found_value,
                "expected_standard": i.expected_standard,
                "suggestion": i.suggestion,
                "context_snippet": i.context_snippet or "",
            }
            for i in check_row.issues
        ],
    }
    return templates.TemplateResponse(
        request=request,
        name="partials/checker_result.html",
        context={"check_id": check_row.id, "report": report},
    )


@router.get("/api/checker/export/{check_id}")
async def export_check_csv(
    check_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    check_row = (
        db.query(DocumentCheck)
        .filter(DocumentCheck.id == check_id, DocumentCheck.user_id == user.id)
        .first()
    )
    if not check_row:
        raise HTTPException(status_code=404, detail="Riwayat pemeriksaan tidak ditemukan.")

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM UTF-8 agar Excel menampilkan karakter Indonesia dengan benar
    writer = csv.writer(buf)
    writer.writerow([
        "No", "Kategori", "Tingkat", "Lokasi",
        "Temuan Dokumen", "Standar Pedoman IBI KKG", "Saran Perbaikan", "Cuplikan Teks",
    ])
    for idx, issue in enumerate(check_row.issues, start=1):
        writer.writerow([
            idx, issue.category, issue.severity, issue.location,
            _csv_safe(issue.found_value), _csv_safe(issue.expected_standard),
            _csv_safe(issue.suggestion), _csv_safe(issue.context_snippet),
        ])

    buf.seek(0)
    safe_name = f"catatan_revisi_{check_row.id}_{check_row.doc_type}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )

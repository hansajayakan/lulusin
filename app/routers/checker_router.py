import csv
import html
import io
import json
import zipfile
import zlib
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, StreamingResponse
from sqlalchemy.orm import Session
from app.auth import require_user
from app.config import settings
from app.database import get_db
from app.models import CheckIssue, DocumentCheck, FormatProfile, User
from app.services import format_profile_service as fps
from app.services.doc_checker_service import (
    doc_checker_service,
    excerpt_parts,
    group_issues,
    score_breakdown,
)
from app.services.ignored_names_service import add_name, covers, ignored_names, is_ignored, save_names, term_of
from app.services.revision_view_service import manuscript_marks, revision_view, standard_figure
from app.templating import templates

router = APIRouter(tags=["Automatic Document Quality Checker"])

MAX_UPLOAD_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_DB_INT = 2**31 - 1  # id di luar rentang INTEGER membuat query gagal (500) alih-alih 404
# Versi lama berhenti mencatat setelah sekian temuan (lihat report_from_row)
LEGACY_FONT_CAP, LEGACY_SPACING_CAP = 35, 25
MAX_UNCOMPRESSED_BYTES = 250 * 1024 * 1024  # proteksi "zip bomb" (.docx adalah arsip ZIP)


def _error_box(message_html: str) -> HTMLResponse:
    return HTMLResponse(
        f'<div role="alert" tabindex="-1" data-result-focus class="pesan-galat">{message_html}</div>'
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


def _recent_checks(db: Session, user: User) -> list[DocumentCheck]:
    return (
        db.query(DocumentCheck)
        .filter(DocumentCheck.user_id == user.id)
        .order_by(DocumentCheck.checked_at.desc())
        .limit(10)
        .all()
    )


def _get_own_check(db: Session, user: User, check_id: int) -> DocumentCheck:
    """Hasil milik pengguna ini. Milik orang lain dijawab sama dengan yang tidak ada (404)."""
    check_row = None
    if 0 < check_id <= MAX_DB_INT:
        check_row = (
            db.query(DocumentCheck)
            .filter(DocumentCheck.id == check_id, DocumentCheck.user_id == user.id)
            .first()
        )
    if not check_row:
        raise HTTPException(status_code=404, detail="Riwayat pemeriksaan tidak ditemukan.")
    return check_row


def _latest_check(db: Session, user: User) -> DocumentCheck | None:
    return (
        db.query(DocumentCheck)
        .filter(DocumentCheck.user_id == user.id)
        .order_by(DocumentCheck.checked_at.desc(), DocumentCheck.id.desc())
        .first()
    )


def report_from_row(row: DocumentCheck, just_ignored: int = 0) -> dict:
    """
    Satu-satunya sumber data laporan, sehingga hasil baru, riwayat, dan refresh selalu sama.
    just_ignored: nomor baris yang baru saja diabaikan; tempatnya diisi tombol Batalkan.
    """
    summary = json.loads(row.summary_json) if row.summary_json else {}
    anchors = summary.get("anchors") or []
    if len(anchors) != len(row.issues):  # hasil versi lama: letaknya di naskah tidak tercatat
        anchors = [None] * len(row.issues)
    issues = [
        {
            "category": i.category,
            "severity": i.severity,
            "location": i.location,
            "found_value": i.found_value,
            "expected_standard": i.expected_standard,
            "suggestion": i.suggestion,
            "context_snippet": i.context_snippet or "",
            "anchor": anchor,
        }
        for i, anchor in zip(row.issues, anchors)
    ]
    standard = summary.get("standard")  # kosong pada hasil dari versi lama
    spacing = sum(1 for i in issues if i["found_value"].startswith("Spasi baris:"))
    fonts = sum(1 for i in issues if i["category"] == "Font & Spasi") - spacing
    all_rows = group_issues(issues)
    names = summary.get("ignored", [])
    for n, item in enumerate(all_rows, start=1):  # nomor tetap sama walau ada nama yang diabaikan
        item["n"] = n
        item["ignored"] = is_ignored(names, item["category"], item["found_value"])
    rows = [r for r in all_rows if not r["ignored"]]
    skipped = [term_of(r["category"], r["found_value"]) for r in all_rows if r["ignored"]]
    sections = summary.get("sections", [])
    view = revision_view([r for r in all_rows if not r["ignored"] or r["n"] == just_ignored], sections, {
        "Tata Letak": row.layout_issues, "Font & Spasi": row.font_spacing_issues,
        "Typo KBBI": row.typo_issues, "Istilah Asing": row.italic_issues,
    })
    return {
        "filename": row.filename,
        "doc_type": row.doc_type,
        "profile_name": row.profile_name,
        "total_paragraphs": row.total_paragraphs,
        "total_words": row.total_words,
        "total_issues": row.total_issues,
        "layout_issues": row.layout_issues,
        "font_spacing_issues": row.font_spacing_issues,
        "typo_issues": row.typo_issues,
        "italic_issues": row.italic_issues,
        "compliance_score": row.compliance_score,
        "print_status": row.print_status,
        "body_detected": row.body_detected,
        "score_parts": score_breakdown({
            "layout_issues": row.layout_issues, "font_spacing_issues": row.font_spacing_issues,
            "typo_issues": row.typo_issues, "italic_issues": row.italic_issues,
        }),
        "default_font": summary.get("default_font", "N/A"),
        "sections": sections,
        "standard": standard,
        "prodi_notice": summary.get("prodi_notice"),
        "maybe_truncated": not standard and (fonts >= LEGACY_FONT_CAP or spacing >= LEGACY_SPACING_CAP),
        "rows": rows,
        "view": view,
        # Nama yang ada di dokumen ini saja; sisanya tetap terbawa untuk pemeriksaan berikutnya
        "ignored": [{"name": name, "count": count} for name in names
                    if (count := sum(covers(name, term) for term in skipped))],
        # Yang diabaikan ikut dikirim supaya tandanya bisa kembali tanpa menggambar ulang naskah
        "manuscript": manuscript_marks(all_rows, sections, summary.get("file")),
    }


def profile_figure(p: FormatProfile | None) -> dict | None:
    """Gambar halaman untuk standar yang dipilih."""
    return p and standard_figure({"left": p.margin_left_cm, "right": p.margin_right_cm,
                                  "top": p.margin_top_cm, "bottom": p.margin_bottom_cm})


def _render_checker_page(request: Request, db: Session, user: User, check_row: DocumentCheck | None = None):
    selected = fps.profile_for_prodi(db, user.program_studi)
    context = {
        "user": user,
        "active_nav": "checker",
        "app_name": settings.APP_NAME,
        "history": _recent_checks(db, user),
        "profiles": fps.active_profiles(db),
        "selected_profile": selected,
        "standard_page": profile_figure(selected),
        "prodi_notice": fps.prodi_notice(db, selected, user.program_studi),
    }
    if check_row:
        context |= {"check_id": check_row.id, "report": report_from_row(check_row)}
    return templates.TemplateResponse(request=request, name="checker.html", context=context)


@router.get("/checker", response_class=HTMLResponse)
async def checker_page(
    request: Request,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    return _render_checker_page(request, db, user)


@router.get("/checker/{check_id:int}", response_class=HTMLResponse)
async def checker_result_page(
    request: Request,
    check_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Halaman penuh dengan hasil tertentu: dipakai saat refresh, bookmark, dan tombol Kembali."""
    return _render_checker_page(request, db, user, _get_own_check(db, user, check_id))


@router.get("/api/checker/profile/{profile_id}", response_class=HTMLResponse)
async def profile_summary(
    request: Request, profile_id: int,
    user: User = Depends(require_user), db: Session = Depends(get_db),
):
    """Ringkasan standar profil (dimuat HTMX saat mahasiswa mengganti pilihan jurusan)."""
    prof = db.get(FormatProfile, profile_id) if 0 < profile_id <= MAX_DB_INT else None
    if not prof or not prof.is_active:
        raise HTTPException(status_code=404, detail="Profil standar tidak ditemukan.")
    return templates.TemplateResponse(
        request=request, name="partials/checker_standard.html",
        context={"p": prof, "standard_page": profile_figure(prof), "oob_notice": True, "prodi_notice": fps.prodi_notice(db, prof, user.program_studi)},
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

    if profile_id is not None:
        chosen = db.get(FormatProfile, profile_id) if 0 < profile_id <= MAX_DB_INT else None
        if not chosen or not chosen.is_active:
            # Jangan diam-diam memakai standar lain dari yang dipilih
            return _error_box(
                "<strong>Standar format tidak tersedia lagi.</strong> Muat ulang halaman ini, "
                "pilih standar lain, lalu pindai kembali."
            )
    profile = fps.resolve_profile(db, profile_id, user.program_studi)
    standard = fps.to_standard(profile) if profile else fps.config_standard()

    try:
        # Parsing XML bersifat CPU-bound: jalankan di threadpool agar server tetap responsif
        report = await run_in_threadpool(
            doc_checker_service.analyze_docx, raw_bytes, filename, doc_type, standard
        )
    except Exception as exc:
        print(f"[Checker] Dokumen gagal dibaca: {type(exc).__name__}: {str(exc)[:200]}")
        return _error_box(
            "<strong>Dokumen tidak bisa dibaca.</strong> Buka berkasnya di Word, pastikan tidak rusak dan tidak "
            "dikunci kata sandi, simpan ulang sebagai .docx, lalu unggah lagi."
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
            {
                "default_font": report["default_font"],
                "sections": report["sections"],
                "standard": report["standard"],
                "body_detected": report["body_detected"],
                # Letak temuan dan sidik berkas, supaya naskah bisa ditandai di browser tanpa menyimpan isinya
                "anchors": [item["anchor"] for item in report["issues"]],
                "file": {"size": size, "crc": zlib.crc32(raw_bytes)},
                "prodi_notice": fps.prodi_notice(db, profile, user.program_studi),
            },
            ensure_ascii=False,
        ),
        checked_at=datetime.now(timezone.utc),
    )
    # Ringkasan dan temuannya disimpan dalam satu transaksi agar tidak ada hasil setengah jadi
    check_row.issues = [
        CheckIssue(
            category=item["category"],
            severity=item["severity"],
            location=item["location"],
            found_value=item["found_value"],
            expected_standard=item["expected_standard"],
            suggestion=item["suggestion"],
            context_snippet=item.get("context_snippet", ""),
        )
        for item in report["issues"]
    ]
    names = ignored_names(_latest_check(db, user))
    if names:
        save_names(check_row, names)
    db.add(check_row)
    db.commit()
    db.refresh(check_row)

    return templates.TemplateResponse(
        request=request,
        name="partials/checker_result.html",
        context={
            "check_id": check_row.id,
            "report": report_from_row(check_row),
            "history": _recent_checks(db, user),
            "oob_history": True,
        },
        headers={"HX-Push-Url": f"/checker/{check_row.id}"},
    )


@router.get("/api/checker/result/{check_id}", response_class=HTMLResponse)
async def load_previous_check(
    request: Request,
    check_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    check_row = _get_own_check(db, user, check_id)
    return templates.TemplateResponse(
        request=request,
        name="partials/checker_result.html",
        context={"check_id": check_row.id, "report": report_from_row(check_row)},
        headers={"HX-Push-Url": f"/checker/{check_row.id}"},
    )


@router.post("/api/checker/result/{check_id}/nama", response_class=HTMLResponse)
def ignore_name(
    request: Request,
    check_id: int,
    istilah: str = Form(..., max_length=500),
    abaikan: bool = Form(True),
    baris: int = Form(0),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    """Tombol "Ini nama, abaikan" dan "Batalkan". Berlaku untuk semua kemunculan nama itu di hasil ini."""
    check_row = _get_own_check(db, user, check_id)
    if abaikan and istilah not in {term_of(i.category, i.found_value) for i in check_row.issues}:
        raise HTTPException(status_code=404, detail="Istilah ini tidak ada di hasil pemeriksaan.")
    # Pemeriksaan berikutnya membaca daftar dari hasil terbaru, jadi hasil itu ikut diperbarui
    for row in sorted({check_row, _latest_check(db, user)}, key=lambda r: r.id):
        db.refresh(row, with_for_update=True)  # dua klik bersamaan tidak saling menimpa
        names = ignored_names(row)
        save_names(row, add_name(names, istilah) if abaikan else [n for n in names if n != istilah])
    db.commit()
    return templates.TemplateResponse(
        request=request,
        name="partials/checker_result.html",
        context={
            "check_id": check_row.id,
            "report": report_from_row(check_row, just_ignored=baris if abaikan else 0),
            "history": _recent_checks(db, user),
            "oob_history": True,
        },
    )


@router.get("/api/checker/export/{check_id}")
async def export_check_csv(
    check_id: int,
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    check_row = _get_own_check(db, user, check_id)

    buf = io.StringIO()
    buf.write("\ufeff")  # BOM UTF-8 agar Excel menampilkan karakter Indonesia dengan benar
    writer = csv.writer(buf)
    writer.writerow([
        "No", "Kategori", "Tingkat", "Lokasi",
        "Temuan Dokumen", "Standar Pedoman IBI KKG", "Saran Perbaikan", "Cuplikan Teks", "Teks untuk Ctrl+F di Word",
    ])
    names = ignored_names(check_row)
    issues = [i for i in check_row.issues if not is_ignored(names, i.category, i.found_value)]
    for idx, issue in enumerate(issues, start=1):
        writer.writerow([
            idx, issue.category, issue.severity, issue.location,
            _csv_safe(issue.found_value), _csv_safe(issue.expected_standard),
            _csv_safe(issue.suggestion), _csv_safe(issue.context_snippet),
            _csv_safe(excerpt_parts(issue.context_snippet, issue.found_value)["find_text"]),
        ])

    buf.seek(0)
    safe_name = f"catatan_revisi_{check_row.id}_{check_row.doc_type}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )

"""
Manajemen Pedoman: ekstraksi PDF -> chunk -> database, serta pedoman bawaan (bootstrap dari JSON).
Seluruh basis pengetahuan Chatbot RAG kini bersumber dari tabel `knowledge_chunks` (yang aktif).
"""
import io
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

from pypdf import PdfReader
from sqlalchemy.orm import Session

from app.config import settings
from app.models import GuidelineDocument, KnowledgeChunk

CHUNK_SIZE = 900
CHUNK_OVERLAP = 180
CATEGORIES = ("magang", "skripsi")


class GuidelineError(ValueError):
    """Galat yang pesannya aman ditampilkan kepada Admin."""


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    """Memotong teks satu halaman menjadi potongan ber-overlap, dengan batas di spasi (tidak memotong kata)."""
    pieces: List[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            cut = text.rfind(" ", start + chunk_size // 2, end)
            if cut > start:
                end = cut
        piece = text[start:end].strip()
        if len(piece) >= 40:
            pieces.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return pieces


def extract_pdf_chunks(raw_bytes: bytes) -> Tuple[int, List[Tuple[int, int, str]]]:
    """Mengembalikan (jumlah_halaman, [(halaman, urutan_potongan, teks)]). CPU-bound: jalankan di threadpool."""
    if not raw_bytes.startswith(b"%PDF"):
        raise GuidelineError("Berkas bukan PDF yang valid.")
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        if reader.is_encrypted:
            if not reader.decrypt(""):
                raise GuidelineError("PDF terproteksi kata sandi. Hapus proteksinya terlebih dahulu.")
        page_count = len(reader.pages)
    except GuidelineError:
        raise
    except Exception as exc:
        raise GuidelineError(f"PDF tidak dapat dibaca ({type(exc).__name__}). Pastikan berkas tidak rusak.") from exc
    if page_count == 0:
        raise GuidelineError("PDF tidak memiliki halaman.")
    if page_count > settings.MAX_GUIDELINE_PAGES:
        raise GuidelineError(f"PDF terlalu panjang (maksimal {settings.MAX_GUIDELINE_PAGES} halaman).")

    chunks: List[Tuple[int, int, str]] = []
    for p_idx, page in enumerate(reader.pages, start=1):
        try:
            text = clean_text(page.extract_text() or "")
        except Exception:
            continue
        if len(text) < 40:
            continue
        for part, piece in enumerate(split_text(text), start=1):
            chunks.append((p_idx, part, piece))
    total_chars = sum(len(c[2]) for c in chunks)
    if not chunks or total_chars < 200:
        raise GuidelineError(
            "Teks tidak terbaca dari PDF ini (kemungkinan hasil scan/gambar). "
            "Gunakan PDF yang memiliki lapisan teks."
        )
    return page_count, chunks


def create_guideline_from_pdf(
    db: Session,
    raw_bytes: bytes,
    *,
    title: str,
    category: str,
    version_label: str | None,
    original_filename: str,
    uploaded_by_id: int | None,
) -> GuidelineDocument:
    if category not in CATEGORIES:
        raise GuidelineError("Kategori pedoman harus 'magang' atau 'skripsi'.")
    title = re.sub(r"\s+", " ", title or "").strip()
    if len(title) < 5:
        raise GuidelineError("Judul pedoman minimal 5 karakter.")
    if db.query(GuidelineDocument).filter(GuidelineDocument.title == title).first():
        raise GuidelineError("Sudah ada pedoman dengan judul yang sama. Gunakan judul/versi yang berbeda.")

    page_count, pieces = extract_pdf_chunks(raw_bytes)

    settings.GUIDELINE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex}.pdf"
    (settings.GUIDELINE_UPLOAD_DIR / stored_name).write_bytes(raw_bytes)

    try:
        doc = GuidelineDocument(
            title=title[:200],
            category=category,
            version_label=(version_label or "").strip()[:60] or None,
            origin="upload",
            original_filename=(original_filename or "pedoman.pdf")[:255],
            stored_filename=stored_name,
            file_size=len(raw_bytes),
            page_count=page_count,
            chunk_count=len(pieces),
            status="active",
            uploaded_by_id=uploaded_by_id,
            uploaded_at=datetime.now(timezone.utc),
        )
        db.add(doc)
        db.flush()
        for page, part, text in pieces:
            db.add(KnowledgeChunk(
                chunk_uid=f"u{doc.id}_p{page}_c{part}",
                guideline_id=doc.id,
                is_active=True,
                source_doc=doc.title,
                category=category,
                page_number=page,
                section_title=f"Halaman {page}",
                content=text,
            ))
        db.commit()
    except Exception:
        db.rollback()
        (settings.GUIDELINE_UPLOAD_DIR / stored_name).unlink(missing_ok=True)
        raise
    db.refresh(doc)
    return doc


def set_status(db: Session, doc: GuidelineDocument, status: str) -> None:
    """Mengarsipkan / mengaktifkan kembali pedoman beserta seluruh potongan teksnya."""
    assert status in ("active", "archived")
    doc.status = status
    doc.archived_at = datetime.now(timezone.utc) if status == "archived" else None
    db.query(KnowledgeChunk).filter(KnowledgeChunk.guideline_id == doc.id).update(
        {KnowledgeChunk.is_active: status == "active"}, synchronize_session=False
    )
    db.commit()


def delete_guideline(db: Session, doc: GuidelineDocument) -> None:
    """Menghapus permanen (hanya untuk pedoman berstatus arsip): potongan teks, record, dan berkas PDF."""
    if doc.status != "archived":
        raise GuidelineError("Arsipkan pedoman terlebih dahulu sebelum menghapusnya permanen.")
    stored = doc.stored_filename
    db.query(KnowledgeChunk).filter(KnowledgeChunk.guideline_id == doc.id).delete(synchronize_session=False)
    db.delete(doc)
    db.commit()
    if stored:
        (settings.GUIDELINE_UPLOAD_DIR / stored).unlink(missing_ok=True)


def bootstrap_builtin_guidelines(db: Session) -> int:
    """
    Pertama kali (tabel guideline_documents masih kosong): membentuk pedoman 'bawaan' dari
    knowledge_base/pedoman_chunks.json dan menautkan data knowledge_chunks yang sudah ada.
    Setelah itu database menjadi sumber kebenaran; JSON tidak dibaca lagi.
    """
    if db.query(GuidelineDocument).count() > 0:
        return 0
    path = settings.KNOWLEDGE_CHUNKS_PATH
    if not path.exists():
        return 0
    with open(path, "r", encoding="utf-8") as f:
        chunks = json.load(f)
    if not chunks:
        return 0

    # Cache embedding lama (sejajar dengan urutan chunk JSON) dipindahkan ke kolom embedding_json
    vectors: List[list] = []
    cache = settings.EMBEDDINGS_CACHE_PATH
    if cache.exists():
        try:
            with open(cache, "r", encoding="utf-8") as f:
                cached = json.load(f)
            if cached.get("model") == settings.GEMINI_EMBEDDING_MODEL and len(cached.get("vectors", [])) == len(chunks):
                vectors = cached["vectors"]
        except Exception:
            vectors = []

    groups: Dict[Tuple[str, str], List[int]] = {}
    for idx, ch in enumerate(chunks):
        groups.setdefault((ch["source_doc"], ch["category"]), []).append(idx)

    existing = {r.chunk_uid: r for r in db.query(KnowledgeChunk).all()}
    json_uids = {str(ch["id"]) for ch in chunks}
    for uid, row in list(existing.items()):
        if uid not in json_uids:  # sisa data tidak dikenal -> dibersihkan
            db.delete(row)
            del existing[uid]

    for (title, category), idxs in groups.items():
        pages = [int(chunks[i].get("page", 1) or 1) for i in idxs]
        doc = GuidelineDocument(
            title=title[:200], category=category, origin="bawaan", status="active",
            original_filename=None, page_count=max(pages), chunk_count=len(idxs),
            uploaded_at=datetime.now(timezone.utc),
        )
        db.add(doc)
        db.flush()
        for i in idxs:
            ch = chunks[i]
            uid = str(ch["id"])
            row = existing.get(uid)
            if row is None:
                row = KnowledgeChunk(chunk_uid=uid, content=ch["content"], source_doc=ch["source_doc"],
                                     category=ch["category"], page_number=int(ch.get("page", 1) or 1),
                                     section_title=(ch.get("section", "") or "")[:200])
                db.add(row)
            row.guideline_id = doc.id
            row.is_active = True
            if vectors and not row.embedding_json:
                row.embedding_json = json.dumps([round(float(x), 6) for x in vectors[i]])
    db.commit()
    print(f"[Pedoman] {len(groups)} pedoman bawaan dibentuk dari {len(chunks)} chunk.")
    return len(groups)

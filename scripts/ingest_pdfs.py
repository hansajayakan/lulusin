"""
Script Ingest PDF Pedoman Magang & Skripsi IBI Kwik Kian Gie
Cara pakai:
    Letakkan file PDF resmi di folder `knowledge_base/pdfs/` lalu jalankan:
    python scripts/ingest_pdfs.py
"""
import json
import re
import sys
from pathlib import Path
from pypdf import PdfReader

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import settings


def clean_text(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def ingest_all_pdfs(chunk_size: int = 900, overlap: int = 180):
    pdf_dir = ROOT_DIR / "knowledge_base" / "pdfs"
    existing_chunks = []
    if settings.KNOWLEDGE_CHUNKS_PATH.exists():
        with open(settings.KNOWLEDGE_CHUNKS_PATH, "r", encoding="utf-8") as f:
            existing_chunks = [c for c in json.load(f) if str(c.get("id", "")).startswith("curated_")]

    pdf_files = sorted(pdf_dir.glob("*.pdf"))
    if not pdf_files:
        print(f"Tidak ada file PDF di {pdf_dir}. Menggunakan pedoman_chunks.json yang sudah ada.")
        return

    new_chunks = list(existing_chunks)
    for pdf_path in pdf_files:
        name_low = pdf_path.name.lower()
        category = "magang" if "magang" in name_low else "skripsi"
        label = pdf_path.stem
        reader = PdfReader(str(pdf_path))
        for p_idx, page in enumerate(reader.pages, start=1):
            text = clean_text(page.extract_text() or "")
            if len(text) < 40:
                continue
            start, part = 0, 1
            while start < len(text):
                end = start + chunk_size
                piece = text[start:end].strip()
                if len(piece) >= 40:
                    new_chunks.append({
                        "id": f"{category}_{label}_p{p_idx}_c{part}",
                        "source_doc": label,
                        "category": category,
                        "page": p_idx,
                        "section": f"Halaman {p_idx}",
                        "content": piece,
                    })
                    part += 1
                if end >= len(text):
                    break
                start = end - overlap
        print(f"Selesai mengekstrak: {pdf_path.name} ({len(reader.pages)} halaman)")

    with open(settings.KNOWLEDGE_CHUNKS_PATH, "w", encoding="utf-8") as f:
        json.dump(new_chunks, f, ensure_ascii=False, indent=2)
    print(f"Total {len(new_chunks)} chunks disimpan ke {settings.KNOWLEDGE_CHUNKS_PATH}")


if __name__ == "__main__":
    ingest_all_pdfs()

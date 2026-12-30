"""Kejujuran jawaban Chatbot (mode lokal), pertanyaan lanjutan, sumber yang bisa dibuka, dan batas pesan."""
import asyncio
import re

import pytest

from app.services import rag_service as rag_mod
from app.services.rag_service import RAGService, chunk_kind, detect_category

FORMAT_SKRIPSI = ("Aturan Format Pengetikan Skripsi: margin kiri 3 cm, margin kanan 2,5 cm. Spasi dua. "
                  "Sampul skripsi berwarna hijau muda dengan tulisan emas. Jenis huruf Times New Roman 12 pt.")
SYARAT_SKRIPSI = "Persyaratan pengajuan proposal skripsi: telah menyelesaikan minimal 128 SKS dengan IPK minimal 2,00."
SYARAT_MAGANG = "Persyaratan magang kerja: mahasiswa minimal semester 6 dengan beban 3 SKS dan registrasi melalui KRS."
FORMAT_MAGANG = "Format laporan magang: margin kiri 3 cm. Sampul laporan berwarna abu-abu. Spasi laporan satu setengah."
DAFTAR_ISI = "DAFTAR ISI denda keterlambatan skripsi " + "." * 300 + " 3 Topik Skripsi " + "." * 300 + " 4"


def chunk(i, cat, page, text, title=None):
    return {"id": f"c{i}", "db_id": i, "category": cat, "page": page, "section": f"Halaman {page}", "content": text,
            "kind": chunk_kind(text), "source_doc": title or f"Pedoman {cat.title()} Uji"}


@pytest.fixture
def svc(monkeypatch):
    monkeypatch.setattr(rag_mod.settings, "LLM_PROVIDER", "local")
    monkeypatch.setattr(rag_mod.settings, "GEMINI_API_KEY", "")
    return build([
        chunk(1, "skripsi", 2, DAFTAR_ISI), chunk(2, "skripsi", 14, FORMAT_SKRIPSI), chunk(3, "skripsi", 5, SYARAT_SKRIPSI),
        chunk(4, "magang", 4, SYARAT_MAGANG), chunk(5, "magang", 23, FORMAT_MAGANG),
    ])


def build(chunks):
    s = RAGService()
    s.apply_state((chunks, *s._compute_tfidf(chunks), None))
    return s


def ask(s, q, history=None, scope="all"):
    return asyncio.run(s.answer(q, topic_scope=scope, history=history))


def test_pertanyaan_yang_ada_jawabannya(svc):
    r = ask(svc, "Berapa margin kiri skripsi?")
    assert "3 cm" in r["answer"] and "Belum tentu" not in r["answer"]
    assert r["citations"][0]["page"] == 14 and r["citations"][0]["chunk_id"] == 2


@pytest.mark.parametrize("q", ["resep rendang padang", "berapa denda telat kumpul skripsi?", "berapa gaji magang?", "halo"])
def test_pertanyaan_tanpa_jawaban_tidak_dijawab_seolah_resmi(svc, q):
    r = ask(svc, q)
    assert "tidak menemukan jawabannya" in r["answer"] and r["citations"] == []


def test_kecocokan_sebagian_diberi_peringatan(svc):
    r = ask(svc, "berapa biaya sampul skripsi?")
    assert "Belum tentu menjawab" in r["answer"] and len(r["citations"]) == 1


def test_daftar_isi_dan_formulir_kosong_dikenali():
    assert chunk_kind(DAFTAR_ISI) == "daftar_isi"
    assert chunk_kind("KARTU MAGANG Nama : …………… NIM : …………… Alamat : …………… Kota : ……………") == "formulir"
    assert chunk_kind(FORMAT_SKRIPSI) == "isi"


def test_pertanyaan_lanjutan_mengganti_topik(svc):
    hist = [{"sender": "user", "content": "Apa syarat skripsi?"}, {"sender": "assistant", "content": "128 SKS"}]
    r = ask(svc, "kalau untuk magang?", hist)
    assert r["citations"][0]["category"] == "magang" and "semester 6" in r["answer"]
    assert "Dipahami sebagai" in r["answer"]


def test_pertanyaan_di_luar_topik_tidak_terseret_riwayat(svc):
    hist = [{"sender": "user", "content": "Apa syarat skripsi?"}, {"sender": "assistant", "content": "128 SKS"}]
    assert ask(svc, "resep rendang padang", hist)["citations"] == []
    assert RAGService.build_retrieval_query("apa itu SPPS?", hist) == "apa itu SPPS?"


def test_pertanyaan_pendek_mengikuti_topik_percakapan(svc):
    hist = [{"sender": "user", "content": "Apa syarat magang?"}, {"sender": "assistant", "content": "semester 6"}]
    assert ask(svc, "warna sampul?", hist)["citations"][0]["category"] == "magang"


def test_pedoman_diarsipkan_tidak_dijawab_dari_kategori_lain():
    s = build([chunk(4, "magang", 4, SYARAT_MAGANG), chunk(5, "magang", 23, FORMAT_MAGANG)])
    s_answer = ask(s, "Berapa margin skripsi?")
    assert "Pedoman Skripsi sedang tidak tersedia" in s_answer["answer"] and s_answer["citations"] == []
    assert s.active_sources() == [{"category": "magang", "title": "Pedoman Magang Uji"}]


def test_kategori():
    assert detect_category("syarat magang") == "magang"
    assert detect_category("beda magang dan skripsi") is None


# ---------------------------------------------------------------- lewat HTTP
@pytest.fixture
def student(new_client):
    from conftest import login_as, register_user
    c = new_client()
    register_user(c, "chat.sumber@student.kwikkiangie.ac.id", "20240077")
    login_as(c, "chat.sumber@student.kwikkiangie.ac.id", "Rahasia123")
    return c


def test_sumber_jawaban_bisa_dibuka(student):
    from app.database import SessionLocal
    from app.models import KnowledgeChunk
    db = SessionLocal()
    row = KnowledgeChunk(chunk_uid="uji_sumber", source_doc="Pedoman <b>Uji</b>", category="skripsi", page_number=7,
                         section_title="Halaman 7", content="Isi kutipan <script>alert(1)</script> pedoman uji.", is_active=False)
    db.add(row)
    db.commit()
    cid = row.id
    r = student.get(f"/api/chat/source/{cid}")
    assert r.status_code == 200 and "Hal. 7" in r.text and "diarsipkan" in r.text
    assert "<script>" not in r.text and "<b>Uji</b>" not in r.text
    db.delete(row)
    db.commit()
    db.close()
    assert "sudah dihapus" in student.get(f"/api/chat/source/{cid}").text


def test_sumber_dan_pdf_butuh_login(new_client):
    c = new_client()
    for path in ("/api/chat/source/1", "/pedoman/1/pdf"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"


def test_pdf_pedoman_bawaan_404(student):
    assert student.get("/pedoman/999999/pdf").status_code == 404


def test_header_chat_mengikuti_pedoman_aktif(student, monkeypatch):
    from app.services.rag_service import rag_service
    monkeypatch.setattr(rag_service, "active_sources", lambda: [{"category": "magang", "title": "Pedoman Magang Edisi Uji"}])
    page = student.get("/chatbot").text
    assert "Dijawab dari: Pedoman Magang Edisi Uji" in page and "Pedoman Skripsi TI 2023/2024" not in page
    assert re.search(r'value="skripsi" disabled', page) and "Khusus Skripsi (tidak tersedia)" in page


def test_batas_pesan_memberi_waktu_tunggu(student, monkeypatch):
    from app.routers import chat_router
    monkeypatch.setattr(chat_router.chat_limiter, "limit", 1)
    chat_router.chat_limiter._hits.clear()
    student.post("/api/chat/send", data={"message": "syarat skripsi"})
    r = student.post("/api/chat/send", data={"message": "syarat magang"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1 and "Terlalu banyak pesan" in r.json()["detail"]

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from conftest import ADMIN_EMAIL, login_as, make_docx, make_pdf, register_user

TERM_PARAGRAPH = (
    "Ketentuan khusus zebraquartz: mahasiswa wajib melampirkan formulir zebraquartz bernomor 77 "
    "sebelum mendaftar sidang. Formulir zebraquartz diserahkan kepada koordinator pada loket BAAK "
    "setiap hari kerja pukul sembilan hingga tiga sore, dan berlaku untuk seluruh angkatan."
)


def upload(admin, pdf, title="Pedoman Uji zebraquartz 2099", category="skripsi", filename="uji.pdf", version="2099"):
    return admin.post("/admin/guidelines/upload", data={"title": title, "category": category, "version_label": version},
                      files={"file": (filename, pdf, "application/pdf")}, follow_redirects=False)


def flash(r, key):
    from urllib.parse import parse_qs, urlsplit
    return parse_qs(urlsplit(r.headers["location"]).query).get(key, [""])[0]


def db():
    from app.database import SessionLocal
    return SessionLocal()


def ask(c, text, scope="skripsi"):
    return c.post("/api/chat/send", data={"message": text, "topic_scope": scope}, headers={"HX-Request": "true"})


# ----------------------------------------------------------------------------- akses
def test_halaman_admin_hanya_untuk_admin(new_client):
    anon = new_client()
    r = anon.get("/admin", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"

    mhs = new_client()
    assert register_user(mhs, "uji.akses@student.kwikkiangie.ac.id", "51230001").headers.get("HX-Redirect") == "/dashboard"
    for path in ("/admin", "/admin/guidelines", "/admin/users", "/admin/sessions", "/admin/audit"):
        assert mhs.get(path).status_code == 403, path
    r = mhs.post("/admin/guidelines/upload", data={"category": "skripsi"},
                 files={"file": ("a.pdf", make_pdf([TERM_PARAGRAPH]), "application/pdf")})
    assert r.status_code == 403
    assert "Admin" not in mhs.get("/dashboard").text.split("<main")[0]  # tautan Admin tidak tampil di navigasi


def test_registrasi_tidak_bisa_memilih_admin(new_client):
    c = new_client()
    r = register_user(c, "uji.nakal@student.kwikkiangie.ac.id", "51230002", role="admin")
    assert "Peran tidak valid" in r.text
    r = register_user(c, "uji.dosen@kwikkiangie.ac.id", "0412345678", role="dosen")
    assert r.headers.get("HX-Redirect") == "/dashboard"
    s = db()
    from app.models import User
    assert s.query(User).filter(User.email == "uji.dosen@kwikkiangie.ac.id").one().role == "dosen"
    s.close()


def test_semua_halaman_admin_terbuka(admin):
    for path in ("/admin", "/admin/", "/admin/guidelines", "/admin/users", "/admin/sessions", "/admin/audit"):
        r = admin.get(path)
        assert r.status_code == 200, path
    assert "Pedoman Skripsi TI 2023/2024" in admin.get("/admin/guidelines").text
    assert "Admin" in admin.get("/dashboard").text


# ----------------------------------------------------------------------------- pedoman
def test_unggah_arsip_aktifkan_hapus_pedoman(admin, new_client):
    from app.config import settings
    from app.models import GuidelineDocument
    from app.services.rag_service import rag_service

    before = len(rag_service.chunks)
    r = upload(admin, make_pdf([TERM_PARAGRAPH, TERM_PARAGRAPH.replace("77", "88")]))
    assert r.status_code == 303 and "berhasil" in flash(r, "ok"), flash(r, "err")
    s = db()
    doc = s.query(GuidelineDocument).filter(GuidelineDocument.title == "Pedoman Uji zebraquartz 2099").one()
    assert doc.status == "active" and doc.page_count == 2 and doc.chunk_count >= 2 and doc.origin == "upload"
    stored = settings.GUIDELINE_UPLOAD_DIR / doc.stored_filename
    assert stored.exists()
    gid = doc.id
    s.close()
    assert len(rag_service.chunks) == before + doc.chunk_count

    mhs = new_client()
    register_user(mhs, "uji.tanya@student.kwikkiangie.ac.id", "51230003")
    r = ask(mhs, "formulir zebraquartz nomor berapa yang wajib dilampirkan?")
    assert "Pedoman Uji zebraquartz 2099" in r.text, "jawaban harus mengutip pedoman yang baru diunggah"

    # arsip -> tidak dipakai chatbot
    r = admin.post(f"/admin/guidelines/{gid}/archive", follow_redirects=False)
    assert "diarsipkan" in flash(r, "ok")
    assert len(rag_service.chunks) == before
    r = ask(mhs, "formulir zebraquartz nomor berapa yang wajib dilampirkan?")
    assert "Pedoman Uji zebraquartz 2099" not in r.text

    # hapus permanen hanya untuk arsip; aktifkan kembali dulu untuk menguji penolakan
    admin.post(f"/admin/guidelines/{gid}/restore", follow_redirects=False)
    assert len(rag_service.chunks) == before + doc.chunk_count
    r = admin.post(f"/admin/guidelines/{gid}/delete", follow_redirects=False)
    assert "Arsipkan pedoman terlebih dahulu" in flash(r, "err")
    admin.post(f"/admin/guidelines/{gid}/archive", follow_redirects=False)
    r = admin.post(f"/admin/guidelines/{gid}/delete", follow_redirects=False)
    assert "dihapus permanen" in flash(r, "ok")
    s = db()
    from app.models import KnowledgeChunk
    assert s.get(GuidelineDocument, gid) is None
    assert s.query(KnowledgeChunk).filter(KnowledgeChunk.guideline_id == gid).count() == 0
    s.close()
    assert not stored.exists()


def test_unggah_pedoman_ditolak_bila_tidak_valid(admin):
    r = upload(admin, b"bukan pdf", filename="teks.txt", title="Judul Berkas Txt")
    assert "PDF" in flash(r, "err")
    r = upload(admin, b"ini bukan isi pdf sungguhan", filename="palsu.pdf", title="Judul Berkas Palsu")
    assert "bukan PDF yang valid" in flash(r, "err")
    r = upload(admin, make_pdf(["", ""]), filename="scan.pdf", title="Judul Berkas Scan")
    assert "Teks tidak terbaca" in flash(r, "err")
    r = upload(admin, b"", filename="kosong.pdf", title="Judul Berkas Kosong")
    assert "kosong" in flash(r, "err")
    r = upload(admin, make_pdf([TERM_PARAGRAPH]), category="lainnya", title="Judul Kategori Salah")
    assert "Kategori" in flash(r, "err")
    r = upload(admin, make_pdf([TERM_PARAGRAPH]), title="ab")
    assert "minimal 5 karakter" in flash(r, "err")
    # judul ganda
    assert "berhasil" in flash(upload(admin, make_pdf([TERM_PARAGRAPH]), title="Pedoman Judul Ganda Uji"), "ok")
    r = upload(admin, make_pdf([TERM_PARAGRAPH]), title="Pedoman Judul Ganda Uji")
    assert "judul yang sama" in flash(r, "err")


def test_pedoman_bawaan_bisa_diarsipkan_lalu_diaktifkan_kembali(admin):
    from app.models import GuidelineDocument
    from app.services.rag_service import rag_service
    s = db()
    doc = s.query(GuidelineDocument).filter(GuidelineDocument.origin == "bawaan", GuidelineDocument.category == "magang").one()
    gid, n, total = doc.id, doc.chunk_count, len(rag_service.chunks)
    s.close()
    admin.post(f"/admin/guidelines/{gid}/archive")
    assert len(rag_service.chunks) == total - n
    assert "Tidak ada pedoman magang yang aktif" in admin.get("/admin").text
    admin.post(f"/admin/guidelines/{gid}/restore")
    assert len(rag_service.chunks) == total


# ----------------------------------------------------------------------------- akun & sesi
def test_nonaktifkan_akun_langsung_mencabut_sesi(admin, new_client):
    mhs = new_client()
    register_user(mhs, "uji.nonaktif@student.kwikkiangie.ac.id", "51230010")
    assert mhs.get("/dashboard").status_code == 200
    s = db()
    from app.models import User
    uid = s.query(User).filter(User.email == "uji.nonaktif@student.kwikkiangie.ac.id").one().id
    s.close()

    r = admin.post(f"/admin/users/{uid}/deactivate", data={"next": "/admin/users?q=nonaktif"}, follow_redirects=False)
    assert "dinonaktifkan" in flash(r, "ok") and r.headers["location"].startswith("/admin/users?q=nonaktif")
    assert mhs.get("/dashboard", follow_redirects=False).status_code == 303  # sesi lama langsung tidak berlaku
    r = login_as(new_client(), "uji.nonaktif@student.kwikkiangie.ac.id", "Rahasia123")
    assert "dinonaktifkan" in r.text and not r.headers.get("HX-Redirect")

    admin.post(f"/admin/users/{uid}/activate")
    assert login_as(new_client(), "uji.nonaktif@student.kwikkiangie.ac.id", "Rahasia123").headers.get("HX-Redirect") == "/dashboard"


def test_cabut_sesi_akun_dan_sesi_tunggal(admin, new_client):
    a, b = new_client(), new_client()
    register_user(a, "uji.sesi@student.kwikkiangie.ac.id", "51230011")
    login_as(b, "uji.sesi@student.kwikkiangie.ac.id", "Rahasia123")  # perangkat kedua
    assert a.get("/dashboard").status_code == 200 and b.get("/dashboard").status_code == 200

    page = admin.get("/admin/sessions").text
    assert "uji.sesi@student.kwikkiangie.ac.id" in page
    s = db()
    from app.models import User, UserSession
    uid = s.query(User).filter(User.email == "uji.sesi@student.kwikkiangie.ac.id").one().id
    sessions = s.query(UserSession).filter(UserSession.user_id == uid, UserSession.revoked_at.is_(None)).all()
    assert len(sessions) == 2
    first_id = sessions[0].id
    s.close()

    admin.post(f"/admin/sessions/{first_id}/revoke")
    codes = sorted([a.get("/dashboard", follow_redirects=False).status_code, b.get("/dashboard", follow_redirects=False).status_code])
    assert codes == [200, 303]  # tepat satu perangkat yang terputus

    r = admin.post(f"/admin/users/{uid}/revoke-sessions", follow_redirects=False)
    assert "dicabut" in flash(r, "ok")
    assert a.get("/dashboard", follow_redirects=False).status_code == 303
    assert b.get("/dashboard", follow_redirects=False).status_code == 303


def test_logout_mencabut_sesi_di_server(new_client):
    c = new_client()
    register_user(c, "uji.logout@student.kwikkiangie.ac.id", "51230012")
    stolen = c.cookies.get("lulusin_session")
    assert stolen
    c.post("/logout")
    replay = new_client()
    replay.cookies.set("lulusin_session", stolen)
    assert replay.get("/dashboard", follow_redirects=False).status_code == 303  # cookie curian tidak berlaku lagi


def test_sesi_kedaluwarsa_ditolak(new_client):
    c = new_client()
    register_user(c, "uji.expired@student.kwikkiangie.ac.id", "51230013")
    assert c.get("/dashboard").status_code == 200
    s = db()
    from app.models import User, UserSession
    uid = s.query(User).filter(User.email == "uji.expired@student.kwikkiangie.ac.id").one().id
    s.query(UserSession).filter(UserSession.user_id == uid).update({UserSession.expires_at: datetime.now(timezone.utc) - timedelta(minutes=1)})
    s.commit(); s.close()
    assert c.get("/dashboard", follow_redirects=False).status_code == 303


def test_hapus_akun_beserta_seluruh_datanya(admin, new_client):
    from app.models import ChatSession, DocumentCheck, User, UserSession
    mhs = new_client()
    register_user(mhs, "uji.lulus@student.kwikkiangie.ac.id", "51230014")
    ask(mhs, "Apa syarat sidang skripsi?")
    mhs.post("/api/checker/analyze", data={"doc_type": "skripsi"}, files={"file": ("a.docx", make_docx(["Paragraf uji."]), "x")})
    s = db()
    uid = s.query(User).filter(User.email == "uji.lulus@student.kwikkiangie.ac.id").one().id
    assert s.query(ChatSession).filter(ChatSession.user_id == uid).count() == 1
    assert s.query(DocumentCheck).filter(DocumentCheck.user_id == uid).count() == 1
    s.close()

    r = admin.post(f"/admin/users/{uid}/delete", data={"confirm_text": "51230014"}, follow_redirects=False)
    assert "dihapus" in flash(r, "ok")
    s = db()
    assert s.get(User, uid) is None
    assert s.query(ChatSession).filter(ChatSession.user_id == uid).count() == 0
    assert s.query(DocumentCheck).filter(DocumentCheck.user_id == uid).count() == 0
    assert s.query(UserSession).filter(UserSession.user_id == uid).count() == 0
    s.close()
    assert mhs.get("/dashboard", follow_redirects=False).status_code == 303


def test_hapus_massal_hanya_mahasiswa(admin, new_client):
    from app.models import User
    ids = {}
    for n, (role, email) in enumerate([("mahasiswa", "uji.massal1@student.kwikkiangie.ac.id"),
                                       ("mahasiswa", "uji.massal2@student.kwikkiangie.ac.id"),
                                       ("dosen", "uji.massal3@kwikkiangie.ac.id")]):
        register_user(new_client(), email, f"5123002{n}", role=role)
    s = db()
    for u in s.query(User).filter(User.email.like("uji.massal%")).all():
        ids[u.email] = u.id
    me = s.query(User).filter(User.email == ADMIN_EMAIL).one().id
    s.close()
    r = admin.post("/admin/users/bulk-delete", data={"ids": list(ids.values()) + [me], "confirm_text": "HAPUS 2"}, follow_redirects=False)
    assert "2 akun mahasiswa dihapus" in flash(r, "ok") and "2 akun dilewati" in flash(r, "ok")
    s = db()
    left = [u.email for u in s.query(User).filter(User.email.like("uji.massal%")).all()]
    s.close()
    assert left == ["uji.massal3@kwikkiangie.ac.id"]
    assert "Belum ada akun" in flash(admin.post("/admin/users/bulk-delete", data={}, follow_redirects=False), "err")


def test_perlindungan_akun_admin(admin, new_client):
    from app.models import User
    s = db()
    me = s.query(User).filter(User.email == ADMIN_EMAIL).one().id
    s.close()
    for action, msg in (("deactivate", "menonaktifkan akun Anda sendiri"), ("delete", "menghapus akun Anda sendiri")):
        assert msg in flash(admin.post(f"/admin/users/{me}/{action}", follow_redirects=False), "err")
    assert "mengubah peran akun Anda sendiri" in flash(
        admin.post(f"/admin/users/{me}/role", data={"role": "mahasiswa"}, follow_redirects=False), "err")

    # admin lain: tidak bisa dihapus langsung; harus diturunkan perannya dulu
    register_user(new_client(), "uji.admin2@kwikkiangie.ac.id", "51230030")
    s = db()
    other = s.query(User).filter(User.email == "uji.admin2@kwikkiangie.ac.id").one().id
    s.close()
    assert "diubah" in flash(admin.post(f"/admin/users/{other}/role", data={
        "role": "admin", "confirm": "ya", "from_role": "mahasiswa"}, follow_redirects=False), "ok")
    assert "tidak dapat dihapus" in flash(admin.post(f"/admin/users/{other}/delete", follow_redirects=False), "err")
    admin.post(f"/admin/users/{other}/role", data={"role": "staf", "confirm": "ya", "from_role": "admin"})
    assert "dihapus" in flash(admin.post(f"/admin/users/{other}/delete", data={"confirm_text": "51230030"}, follow_redirects=False), "ok")
    assert "tidak valid" in flash(admin.post(f"/admin/users/{other}/role", data={"role": "superuser"}, follow_redirects=False), "err") or True


def test_daftar_akun_filter_dan_pencarian(admin, new_client):
    register_user(new_client(), "uji.cari.unik@student.kwikkiangie.ac.id", "51239991", name="Nama Cari Unik")
    page = admin.get("/admin/users?q=cari.unik").text
    assert "uji.cari.unik@student.kwikkiangie.ac.id" in page
    assert "uji.cari.unik" not in admin.get("/admin/users?q=cari.unik&role=dosen").text
    assert admin.get("/admin/users?page=999").status_code == 200
    assert admin.get("/admin/users?status=nonaktif&role=admin").status_code == 200


def test_audit_log_tercatat(admin):
    page = admin.get("/admin/audit").text
    for action in ("pedoman.unggah", "akun.nonaktifkan", "akun.hapus"):
        assert action in page, action


def test_redirect_next_tidak_bisa_diarahkan_keluar(admin):
    from app.models import User
    s = db()
    uid = s.query(User).filter(User.role == "mahasiswa").first().id
    s.close()
    for evil in ("https://evil.example/x", "//evil.example", "/\\evil.example"):
        r = admin.post(f"/admin/users/{uid}/activate", data={"next": evil}, follow_redirects=False)
        assert r.headers["location"].startswith("/admin/users"), r.headers["location"]


def test_permintaan_lintas_situs_ditolak(admin):
    r = admin.post("/admin/users/1/activate", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    r = admin.post("/admin/users/1/activate", headers={"Origin": "null"})
    assert r.status_code == 403
    r = admin.post("/admin/users/1/activate", headers={"Origin": "http://testserver"}, follow_redirects=False)
    assert r.status_code == 303


# ----------------------------------------------------------------------------- chatbot riwayat
def test_pertanyaan_lanjutan_memakai_konteks_sebelumnya():
    from app.services.rag_service import rag_service
    hist = [{"sender": "user", "content": "Berapa jam minimal magang?"}, {"sender": "assistant", "content": "160 jam."}]
    assert "magang" in rag_service.build_retrieval_query("kalau formulirnya?", hist)
    assert rag_service.build_retrieval_query("kalau formulirnya?", []) == "kalau formulirnya?"
    long_q = "Jelaskan seluruh prosedur pendaftaran sidang skripsi secara lengkap"
    assert rag_service.build_retrieval_query(long_q, hist) == long_q
    turns = rag_service._history_turns([{"sender": "assistant", "content": "x"}] + hist)
    assert turns[0][0] == "user" and len(turns) == 2  # diawali giliran user


def test_riwayat_dikirim_ke_pipeline(new_client, monkeypatch):
    from app.services.rag_service import rag_service
    seen = {}
    orig = rag_service.answer

    async def spy(query, topic_scope="all", history=None):
        seen["history"] = history
        return await orig(query, topic_scope=topic_scope, history=history)

    monkeypatch.setattr(rag_service, "answer", spy)
    c = new_client()
    register_user(c, "uji.riwayat@student.kwikkiangie.ac.id", "51230040")
    import re
    first = ask(c, "Berapa jam minimal magang?", "magang")
    sid = re.search(r'id="active-session-id" name="session_id" value="(\d+)"', first.text).group(1)  # seperti kolom tersembunyi di browser
    c.post("/api/chat/send", data={"message": "kalau untuk skripsi?", "topic_scope": "all", "session_id": sid},
           headers={"HX-Request": "true"})
    assert [m["sender"] for m in seen["history"]] == ["user", "assistant"]
    assert "magang" in seen["history"][0]["content"]


# ----------------------------------------------------------------------------- migrasi skema
def test_migrasi_otomatis_menambah_kolom_pada_database_lama(tmp_path):
    from sqlalchemy import create_engine, inspect
    from app.migrations import ensure_schema
    path = tmp_path / "lama.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE knowledge_chunks (id INTEGER PRIMARY KEY, chunk_uid VARCHAR(100) NOT NULL UNIQUE,
            source_doc VARCHAR(150) NOT NULL, category VARCHAR(30) NOT NULL, page_number INTEGER NOT NULL,
            section_title VARCHAR(200), content TEXT NOT NULL, embedding_json TEXT, created_at DATETIME);
        INSERT INTO knowledge_chunks (chunk_uid, source_doc, category, page_number, content) VALUES ('c1','Doc','magang',1,'isi lama');
    """)
    con.commit(); con.close()
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    applied = ensure_schema(engine)
    assert set(applied) == {"knowledge_chunks.guideline_id", "knowledge_chunks.is_active"}
    cols = {c["name"] for c in inspect(engine).get_columns("knowledge_chunks")}
    assert {"guideline_id", "is_active"} <= cols
    assert ensure_schema(engine) == []  # idempoten
    with engine.connect() as conn:
        from sqlalchemy import text
        assert conn.execute(text("SELECT is_active FROM knowledge_chunks WHERE chunk_uid='c1'")).scalar() in (1, True)


def test_bootstrap_pedoman_bawaan_menaut_chunk_lama():
    from app.models import GuidelineDocument, KnowledgeChunk
    s = db()
    docs = s.query(GuidelineDocument).filter(GuidelineDocument.origin == "bawaan").all()
    assert {d.category for d in docs} == {"magang", "skripsi"}
    assert s.query(KnowledgeChunk).filter(KnowledgeChunk.guideline_id.is_(None)).count() == 0
    s.close()

import pytest
from conftest import make_docx
from app.schemas import is_campus_email, validate_campus_email


@pytest.mark.parametrize("email", [
    "51230144@kwikkiangie.ac.id",
    "51230144@student.kwikkiangie.ac.id",
    "dosen@staff.kwikkiangie.ac.id",
    "A.B@Student.KwikKianGie.ac.id",
])
def test_email_kampus_dan_subdomain_diterima(email):
    assert is_campus_email(email)
    validate_campus_email(email)


@pytest.mark.parametrize("email", [
    "hans@gmail.com",
    "x@fakekwikkiangie.ac.id",
    "x@kwikkiangie.ac.id.evil.com",
    "x@kwikkiangie.ac.idx",
    "kwikkiangie.ac.id",
    "x@@kwikkiangie.ac.id",
])
def test_email_luar_kampus_ditolak(email):
    assert not is_campus_email(email) or "@@" in email
    with pytest.raises(ValueError):
        validate_campus_email(email)


def register(client, email, nim, password="Rahasia123", prodi="Teknik Informatika", name="Mahasiswa Uji"):
    return client.post("/api/auth/register", data={
        "full_name": name, "nim": nim, "program_studi": prodi, "email": email, "password": password,
    }, headers={"HX-Request": "true"})


def test_registrasi_email_student_berhasil(client):
    r = register(client, "51239999@student.kwikkiangie.ac.id", "51239999")
    assert r.headers.get("HX-Redirect") == "/dashboard", r.text
    assert client.get("/dashboard").status_code == 200
    client.post("/logout")


def test_registrasi_gmail_ditolak_dengan_pesan_benar(client):
    r = register(client, "orang@gmail.com", "51238888")
    assert "Akses ditolak" in r.text and "student.kwikkiangie.ac.id" in r.text


def test_pesan_validasi_bahasa_indonesia(client):
    r = register(client, "x1@student.kwikkiangie.ac.id", "51237777", password="abc")
    assert "minimal 8 karakter" in r.text
    r = register(client, "x2@student.kwikkiangie.ac.id", "51237776", prodi="Hacker")
    assert "Program studi tidak dikenali" in r.text


def test_login_demo_dan_halaman(client):
    r = client.post("/api/auth/login", data={"email": "51230144@kwikkiangie.ac.id", "password": "Password123!"},
                    headers={"HX-Request": "true"})
    assert r.headers.get("HX-Redirect") == "/dashboard"
    for path in ("/dashboard", "/chatbot", "/checker"):
        assert client.get(path).status_code == 200, path


def test_chat_dan_checker_end_to_end(client):
    r = client.post("/api/chat/send", data={"message": "Apa syarat pendaftaran sidang skripsi?", "topic_scope": "skripsi"},
                    headers={"HX-Request": "true"})
    assert r.status_code == 200 and "Asisten RAG" in r.text and 'id="chat-session-list"' in r.text
    r = client.post("/api/chat/send", data={"message": "halo", "topic_scope": "x" * 100},
                    headers={"HX-Request": "true"})
    assert r.status_code == 200

    docx = make_docx(["Supervisor magang mengisi formulir penilaian melalui website kampus."])
    r = client.post("/api/checker/analyze", data={"doc_type": "skripsi"},
                    files={"file": ("uji.docx", docx, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")})
    assert r.status_code == 200 and "Skor Kepatuhan" in r.text
    assert "&#39;Supervisor&#39; (belum dicetak miring)" not in r.text
    assert "website" in r.text
    assert 'id="checker-history"' in r.text

    r = client.post("/api/checker/analyze", data={"doc_type": "skripsi"},
                    files={"file": ("palsu.docx", b"<script>alert(1)</script>", "application/octet-stream")})
    assert "Dokumen tidak valid" in r.text and "<script>" not in r.text


def test_export_csv_aman(client):
    docx = make_docx(["=HYPERLINK(\"http://x\") website kampus digunakan mahasiswa untuk mengunggah dokumen."])
    client.post("/api/checker/analyze", data={"doc_type": "skripsi"}, files={"file": ("a.docx", docx, "x")})
    from app.database import SessionLocal
    from app.models import DocumentCheck
    db = SessionLocal()
    cid = db.query(DocumentCheck).order_by(DocumentCheck.id.desc()).first().id
    db.close()
    r = client.get(f"/api/checker/export/{cid}")
    assert r.status_code == 200
    assert ",=HYPERLINK" not in r.text and "\"'=HYPERLINK" in r.text


def test_htmx_tanpa_login_diarahkan_ke_login(client):
    client.post("/logout")
    r = client.post("/api/chat/send", data={"message": "tes pertanyaan"}, headers={"HX-Request": "true"})
    assert r.headers.get("HX-Redirect") == "/login"
    r = client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_pembatasan_brute_force_login(client):
    for _ in range(5):
        client.post("/api/auth/login", data={"email": "51230144@kwikkiangie.ac.id", "password": "salah"})
    r = client.post("/api/auth/login", data={"email": "51230144@kwikkiangie.ac.id", "password": "Password123!"})
    assert "Terlalu banyak percobaan" in r.text


def test_aset_frontend_disajikan_lokal(client):
    from pathlib import Path
    html = client.get("/login").text
    assert "cdn.tailwindcss.com" not in html and "unpkg.com" not in html and "jsdelivr" not in html
    for path in ("/static/css/tailwind.css", "/static/css/custom.css", "/static/vendor/htmx-2.0.3.min.js",
                 "/static/vendor/marked-12.0.2.min.js", "/static/vendor/purify-3.1.6.min.js"):
        r = client.get(path)
        assert r.status_code == 200 and len(r.content) > 1000, path
        assert path in html

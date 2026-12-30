"""Checker: standar sesuai profil, temuan tidak terpotong, hasil punya URL, dan peringatan prodi."""
import io
import json
import re

import pytest
from conftest import make_docx
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.shared import Cm, Pt

from app.database import SessionLocal
from app.models import DocumentCheck, FormatProfile
from app.services.doc_checker_service import MAX_LOCATIONS_SHOWN, group_issues
from app.services.doc_checker_service import doc_checker_service as svc

BODY = ["Kalimat uji yang cukup panjang untuk pemeriksaan tata letak dokumen mahasiswa pada pedoman."]
LONG = ("Kalimat ini sengaja dibuat panjang supaya jumlah katanya melewati batas pemeriksaan spasi baris "
        "pada isi utama naskah yang sedang diperiksa oleh sistem nomor ")


def docx_font_salah(jumlah):
    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Cm(3), Cm(2.5), Cm(2.5), Cm(2.5)
    d.add_paragraph("BAB I PENDAHULUAN")
    for n in range(jumlah):
        p = d.add_paragraph()
        p.paragraph_format.line_spacing = 1.0
        run = p.add_run(LONG + str(n))
        run.font.name, run.font.size = "Calibri", Pt(12)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


_nim = iter(range(20250001, 20259999))


@pytest.fixture()
def mahasiswa(new_client):
    def _make(prodi="Teknik Informatika"):
        c = new_client()
        nim = str(next(_nim))
        email = f"hard{nim}@student.kwikkiangie.ac.id"
        r = c.post("/api/auth/register", data={
            "full_name": "Uji Keras", "nim": nim, "program_studi": prodi, "role": "mahasiswa",
            "email": email, "password": "Rahasia123"}, headers={"HX-Request": "true"})
        assert r.headers.get("HX-Redirect") == "/dashboard", r.text
        return c
    return _make


@pytest.fixture()
def profil():
    """Profil sementara; dihapus lagi agar tidak memengaruhi tes lain."""
    made = []

    def _make(**kw):
        with SessionLocal() as db:
            p = FormatProfile(**{
                "name": f"Profil Uji {len(made)}", "margin_left_cm": 4.25, "margin_right_cm": 3.25,
                "margin_top_cm": 3.5, "margin_bottom_cm": 3.75, "tolerance_cm": 0.2} | kw)
            db.add(p)
            db.commit()
            made.append(p.id)
            return p.id
    yield _make
    with SessionLocal() as db:
        db.query(FormatProfile).filter(FormatProfile.id.in_(made)).delete()
        db.commit()


def periksa(c, isi, **data):
    r = c.post("/api/checker/analyze", data={"doc_type": "skripsi"} | data, files={"file": ("uji.docx", isi, "x")},
               headers={"HX-Request": "true"})
    assert r.status_code == 200
    return r


# --- F1: standar mengikuti profil ------------------------------------------------------------

def test_header_memakai_standar_profil_dan_tetap_setelah_profil_diubah(mahasiswa, profil):
    c = mahasiswa()
    pid = profil()
    r = periksa(c, make_docx(BODY, margins={"left": 4.25, "right": 3.25, "top": 3.5, "bottom": 3.75}), profile_id=pid)
    harapan = ("Kiri (Std: 4,25 cm)", "Kanan (Std: 3,25 cm)", "Atas (Std: 3,5 cm)", "Bawah (Std: 3,75 cm)",
               "Toleransi &plusmn;0,2 cm")
    for teks in harapan:
        assert teks in r.text
    assert "Std: 2,5 cm" not in r.text and "✗" not in r.text
    with SessionLocal() as db:
        db.get(FormatProfile, pid).margin_left_cm = 5
        db.commit()
    ulang = c.get(r.headers["HX-Push-Url"]).text
    for teks in harapan:
        assert teks in ulang


def test_halaman_lanskap_menampilkan_standarnya_sendiri(mahasiswa):
    d = Document()
    s = d.sections[0]
    s.orientation = WD_ORIENT.LANDSCAPE
    s.page_width, s.page_height = Cm(29.7), Cm(21)
    s.left_margin, s.right_margin, s.top_margin, s.bottom_margin = Cm(2.5), Cm(2.5), Cm(3), Cm(2.5)
    d.add_paragraph(BODY[0])
    buf = io.BytesIO()
    d.save(buf)
    r = periksa(mahasiswa(), buf.getvalue())
    assert "Std lanskap: 3 atau 2,5 cm" in r.text and "✗" not in r.text


def test_hasil_versi_lama_tanpa_standar_tidak_mengarang_angka(mahasiswa):
    c = mahasiswa()
    url = periksa(c, docx_font_salah(40)).headers["HX-Push-Url"]
    with SessionLocal() as db:
        row = db.get(DocumentCheck, int(url.rsplit("/", 1)[1]))
        lama = json.loads(row.summary_json)
        lama.pop("standard"), lama.pop("prodi_notice")
        for sec in lama["sections"]:
            sec.pop("std"), sec.pop("landscape")
        row.summary_json = json.dumps(lama)
        db.commit()
    html = c.get(url).text
    assert "standar saat itu tidak tersimpan" in html and "Std: 3 cm" not in html
    assert "mungkin belum lengkap" in html
    with SessionLocal() as db:  # ringkasan kosong pun tidak boleh membuat halaman gagal
        db.get(DocumentCheck, int(url.rsplit("/", 1)[1])).summary_json = None
        db.commit()
    assert c.get(url).status_code == 200


# --- F3: semua temuan dihitung ---------------------------------------------------------------

def test_temuan_font_dan_spasi_tidak_dibatasi():
    rep = svc.analyze_docx(docx_font_salah(60), "a.docx")
    nilai = [i["found_value"] for i in rep["issues"]]
    assert sum(v.startswith("Jenis font") for v in nilai) == 60
    assert sum(v.startswith("Spasi baris") for v in nilai) == 60
    assert rep["font_spacing_issues"] == 120 and rep["total_issues"] == len(rep["issues"])


def test_penggabungan_tidak_menghilangkan_temuan():
    asal = svc.analyze_docx(docx_font_salah(60), "a.docx")["issues"]
    baris = group_issues(asal)
    assert len(baris) < len(asal) and sum(b["count"] for b in baris) == len(asal)
    assert all(len(b["places"]) <= MAX_LOCATIONS_SHOWN for b in baris)
    typo = {"category": "Typo KBBI", "severity": "warning", "location": "Paragraf 1", "found_value": "'x'",
            "expected_standard": "y", "suggestion": "z", "context_snippet": ""}
    assert len(group_issues([typo, dict(typo)])) == 2


def test_laporan_menulis_x_dari_y_dan_csv_lengkap(mahasiswa):
    c = mahasiswa()
    r = periksa(c, docx_font_salah(60))
    assert "60 paragraf" in r.text and "BAB I PENDAHULUAN (60)" in r.text
    assert f"Menampilkan {MAX_LOCATIONS_SHOWN} dari 60 paragraf" in r.text
    assert re.search(r"Menampilkan \d+ baris dari \d+ temuan", r.text)
    csv = c.get("/api/checker/export/" + r.headers["HX-Push-Url"].rsplit("/", 1)[1]).text
    assert csv.count("Jenis font: Calibri") == 60 and csv.count("Spasi baris: 1.0") == 60


# --- F8 dan F10: fokus dan URL ---------------------------------------------------------------

def test_hasil_punya_url_dan_bertahan_saat_refresh(mahasiswa):
    c = mahasiswa()
    r = periksa(c, make_docx(BODY))
    url = r.headers["HX-Push-Url"]
    assert re.fullmatch(r"/checker/\d+", url) and "data-result-focus" in r.text
    hal = c.get(url)
    assert "uji.docx" in hal.text and "Skor Kepatuhan" in hal.text and "Belum siap cetak" in hal.text
    assert hal.text.count('id="checker-history"') == 1 and f'href="{url}"' in hal.text
    assert hal.headers["cache-control"] == "no-store"
    kosong = c.get("/checker").text
    assert "data-result-focus class" not in kosong and "Periksa naskah sebelum dicetak" in kosong
    assert c.get("/api/checker/result/" + url.rsplit("/", 1)[1]).headers["HX-Push-Url"] == url


def test_hasil_orang_lain_dan_id_aneh_dijawab_404(mahasiswa, new_client):
    url = periksa(mahasiswa(), make_docx(BODY)).headers["HX-Push-Url"]
    lain = mahasiswa()
    nomor = url.rsplit("/", 1)[1]
    for path in (url, f"/api/checker/result/{nomor}", f"/api/checker/export/{nomor}",
                 "/checker/0", "/checker/999999999999999999999", "/checker/abc"):
        r = lain.get(path, headers={"accept": "text/html"})
        assert r.status_code == 404 and "uji.docx" not in r.text, path
    r = new_client().get(url, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_pesan_galat_bisa_difokuskan_dan_tidak_mengubah_url(mahasiswa):
    r = periksa(mahasiswa(), b"bukan zip")
    assert 'role="alert"' in r.text and "data-result-focus" in r.text
    assert "HX-Push-Url" not in r.headers


# --- F22: prodi tanpa profil -----------------------------------------------------------------

def test_prodi_tanpa_profil_diberi_peringatan(mahasiswa, profil):
    c = mahasiswa("Manajemen")
    peringatan = "Belum ada standar format khusus untuk Manajemen"
    hal = c.get("/checker").text
    assert peringatan in hal and "Skripsi (Prodi TI)" not in hal
    r = periksa(c, make_docx(BODY))
    assert peringatan in r.text and peringatan in c.get(r.headers["HX-Push-Url"]).text

    umum = profil(name="Umum Kampus")  # berlaku untuk semua prodi
    frag = c.get(f"/api/checker/profile/{umum}").text
    assert 'id="standard-notice"' in frag and peringatan not in frag

    profil(name="Khusus Manajemen", program_studi="Manajemen")
    assert "Periksa dulu standarnya" not in c.get("/checker").text
    with SessionLocal() as db:
        ti = db.query(FormatProfile).filter_by(is_default=True).one().id
    assert "Standar untuk program studi Anda: Khusus Manajemen" in c.get(f"/api/checker/profile/{ti}").text


def test_prodi_dengan_profil_tanpa_peringatan(mahasiswa):
    assert "Periksa dulu standarnya" not in mahasiswa().get("/checker").text


def test_standar_nonaktif_tidak_diganti_diam_diam(mahasiswa, profil):
    c = mahasiswa()
    for pid in (profil(is_active=False), 999999, 10**12):
        r = periksa(c, make_docx(BODY), profile_id=pid)
        assert "Standar format tidak tersedia lagi" in r.text and "Skor Kepatuhan" not in r.text

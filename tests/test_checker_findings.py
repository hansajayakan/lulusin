"""Checker: status cetak yang jujur, lokasi yang bisa dicari di Word, dan kutipan yang memuat kata salah."""
import io
import re

import pytest
from conftest import make_docx
from docx import Document
from docx.shared import Cm, Pt
from test_checker_hardening import docx_font_salah, mahasiswa, periksa  # noqa: F401  (fixture)

from app.services.doc_checker_service import (
    MAX_LOCATION_LEN, doc_checker_service as svc, excerpt_parts, group_issues, make_excerpt,
    make_location, score_breakdown,
)

PEMBUKA = ("Penelitian ini membahas kebutuhan mahasiswa tingkat akhir dalam menyusun naskah sesuai pedoman kampus "
           "dan menjelaskan langkah kerja yang dipakai oleh peneliti selama satu semester penuh, ")


def buat(isi, margin_kiri=3.0):
    """isi: daftar teks, (teks, gaya), atau list baris tabel. Font dan spasi sudah benar."""
    d = Document()
    d.styles["Normal"].font.name, d.styles["Normal"].font.size = "Times New Roman", Pt(12)
    d.styles["Normal"].paragraph_format.line_spacing = 2.0
    s = d.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin, s.right_margin, s.top_margin, s.bottom_margin = Cm(margin_kiri), Cm(2.5), Cm(2.5), Cm(2.5)
    for item in isi:
        if isinstance(item, list):
            t = d.add_table(rows=len(item), cols=len(item[0]))
            for r, baris in enumerate(item):
                for k, nilai in enumerate(baris):
                    t.cell(r, k).text = nilai
            continue
        teks, gaya = item if isinstance(item, tuple) else (item, None)
        p = d.add_paragraph(style=gaya)
        p.add_run(teks).font.name = "Times New Roman"
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def lokasi(isi, kata):
    rep = svc.analyze_docx(buat(isi), "a.docx")
    return [i["location"] for i in rep["issues"] if kata in i["found_value"]]


# --- F5: lokasi ------------------------------------------------------------------------------

def test_lokasi_memakai_bab_subbab_dan_urutan_paragraf():
    isi = ["Mahasiswa membuka website kampus.", "BAB I", "PENDAHULUAN", "1.1 Latar Belakang", "Paragraf pembuka biasa.",
           "", "Data diambil dari website kampus.", "BAB II TINJAUAN PUSTAKA", ("Landasan Teori", "Heading 2"),
           "Teori tentang website kampus.", [["Nama", "Alamat website kampus"]]]
    assert lokasi(isi, "website") == [
        "BAB I PENDAHULUAN › 1.1 Latar Belakang › paragraf ke-2",
        "BAB II TINJAUAN PUSTAKA › Landasan Teori › paragraf ke-1",
        "BAB II TINJAUAN PUSTAKA › Landasan Teori › tabel ke-1, baris 1, kolom 2",
    ]


def test_baris_daftar_isi_dan_kalimat_tidak_dianggap_judul_bab():
    isi = ["BAB I PENDAHULUAN", "BAB II TINJAUAN PUSTAKA\t12", "BAB III METODE ........ 20",
           "BAB II membahas teori yang dipakai.", "Data diambil dari website kampus."]
    assert lokasi(isi, "website")[0].startswith("BAB I PENDAHULUAN › paragraf ke-")


def test_lokasi_selalu_muat_di_kolom_database():
    loc = make_location("BAB II " + "SANGAT PANJANG " * 9, "2.1 " + "Judul Panjang " * 9, "tabel ke-123, baris 1234, kolom 12")
    assert len(loc) <= MAX_LOCATION_LEN and loc.endswith("tabel ke-123, baris 1234, kolom 12")


def test_temuan_gabungan_diringkas_per_bab_dan_hasil_lama_tetap_terbaca():
    dasar = {"category": "Font & Spasi", "severity": "warning", "found_value": "Jenis font: Calibri",
             "expected_standard": "TNR", "suggestion": "Ganti", "context_snippet": "abc"}
    baru = [dasar | {"location": f"BAB {b} › paragraf ke-{n}"} for b, j in (("I", 3), ("II", 2)) for n in range(j)]
    assert group_issues(baru)[0]["where"] == "BAB I (3); BAB II (2)"
    lama = [dasar | {"location": f"Paragraf {n}"} for n in range(1, 8)]
    assert group_issues(lama)[0]["where"] == "No. 1, 2, 3, 4, 5, dan 2 lainnya"


# --- F11: kutipan ----------------------------------------------------------------------------

@pytest.mark.parametrize("kata", ["website", "survey", "user interface", "penelitain"])
def test_kutipan_memuat_kata_salah_di_akhir_paragraf_panjang(kata):
    teks = PEMBUKA + PEMBUKA + f"lalu hasilnya {kata} dipakai untuk menarik kesimpulan akhir."
    temuan = [i for i in svc.analyze_docx(make_docx([teks]), "a.docx")["issues"] if f"'{kata}'" in i["found_value"]]
    assert temuan, kata
    for i in temuan:
        bagian = excerpt_parts(i["context_snippet"], i["found_value"])
        assert bagian["hit"] == kata
        assert bagian["find_text"] in teks and kata in bagian["find_text"] and len(bagian["find_text"]) <= 110


def test_kutipan_font_dimulai_dari_teks_yang_bermasalah():
    d = Document(io.BytesIO(buat(["BAB I PENDAHULUAN"])))
    p = d.add_paragraph()
    p.add_run(PEMBUKA).font.name = "Times New Roman"
    p.add_run("bagian tempelan ini memakai huruf lain.").font.name = "Calibri"
    buf = io.BytesIO()
    d.save(buf)
    i = next(i for i in svc.analyze_docx(buf.getvalue(), "a.docx")["issues"] if "Calibri" in i["found_value"])
    assert i["context_snippet"].startswith("…bagian tempelan")


def test_teks_cari_aman_untuk_kotak_find_word():
    b = excerpt_parts("Kolom satu\twebsite kampus^2\nbaris lain", "'website' (belum dicetak miring)")
    assert b["hit"] == "website" and b["find_text"] == "website kampus^^2"
    assert excerpt_parts("pakai real-time/online data", "'real time online' (belum dicetak miring)")["hit"] == "real-time/online"
    assert excerpt_parts("", "3.5 cm") == {"before": "", "hit": "", "after": "", "find_text": ""}
    panjang = excerpt_parts("x" * 300, "'y'")
    assert panjang["hit"] == "" and 0 < len(panjang["find_text"]) <= 110
    assert make_excerpt("pendek saja", 0, 6) == "pendek saja"


def test_laporan_menandai_kata_dan_mengamankan_html(mahasiswa):  # noqa: F811
    r = periksa(mahasiswa(), make_docx(['Alamat "<b>website</b>" kampus dipakai mahasiswa.']))
    assert re.search(r"<mark[^>]*>website</mark>", r.text) and "<b>website" not in r.text
    assert 'data-copy-text="Alamat &#34;&lt;b&gt;website' in r.text


# --- F4 dan F17: kesimpulan ------------------------------------------------------------------

def test_margin_salah_berarti_belum_siap_walau_skor_tinggi(mahasiswa):  # noqa: F811
    c = mahasiswa()
    r = periksa(c, buat(["BAB I PENDAHULUAN", "Kalimat singkat yang rapi."], margin_kiri=2.0))
    assert "Belum siap cetak" in r.text and "Skor Kepatuhan 92%" in r.text
    assert "Perbaiki dulu 1 temuan tata letak." in r.text
    for path in ("/checker", "/dashboard"):
        hal = c.get(path).text
        assert "Belum siap</span>" in hal and "skor 92%" in hal


def test_hanya_temuan_bahasa_berarti_tinjau_dulu(mahasiswa):  # noqa: F811
    r = periksa(mahasiswa(), buat(["BAB I PENDAHULUAN", "Mahasiswa membuka website kampus."]))
    assert "Tinjau dulu sebelum mencetak" in r.text and "Masih ada 1 temuan bahasa" in r.text


def test_tanpa_temuan_tidak_menjanjikan_lebih_dari_yang_diperiksa(mahasiswa):  # noqa: F811
    r = periksa(mahasiswa(), buat(["BAB I PENDAHULUAN", "Kalimat singkat yang rapi."]))
    assert "Lolos pemeriksaan otomatis" in r.text and "Memenuhi Standar" not in r.text
    assert re.search(r'id="belum-diperiksa"[^>]* open', r.text) and "Nomor halaman" in r.text


def test_dokumen_tanpa_judul_bab_tidak_dinyatakan_lolos(mahasiswa):  # noqa: F811
    r = periksa(mahasiswa(), buat([("PENDAHULUAN", "Heading 1"), "Kalimat singkat yang rapi."]))
    assert "Lolos pemeriksaan" not in r.text and "Pemeriksaan belum lengkap" in r.text


def test_rincian_skor_sama_dengan_skor():
    rep = svc.analyze_docx(docx_font_salah(12), "a.docx")
    assert sum(p["points"] for p in score_breakdown(rep)) == rep["compliance_score"] == 75.0


def test_csv_memuat_teks_untuk_dicari(mahasiswa):  # noqa: F811
    c = mahasiswa()
    r = periksa(c, buat(["BAB I PENDAHULUAN", PEMBUKA + "lalu mahasiswa membuka website kampus."]))
    csv = c.get("/api/checker/export/" + r.headers["HX-Push-Url"].rsplit("/", 1)[1]).text
    assert "Teks untuk Ctrl+F di Word" in csv and "BAB I PENDAHULUAN › paragraf ke-1" in csv

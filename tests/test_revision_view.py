"""Tampilan catatan revisi: koreksi, gambar halaman berskala, dan kutipan di dalamnya."""
import re

import pytest
from conftest import make_docx, register_user
from lxml import html

from app.services.doc_checker_service import doc_checker_service as svc, group_issues
from app.services.revision_view_service import correction, page_excerpts, page_figure, revision_view

SALAH = {"left": 4, "right": 2.5, "top": 2.5, "bottom": 2}
ISI = ["BAB I PENDAHULUAN", "Pada praktek di kampus, banyak mahasiwa memakai website untuk mengurus berkas magang setiap semester."]


def temuan(category, found, expected, location="BAB I › paragraf ke-1"):
    return correction({"category": category, "found_value": found, "expected_standard": expected,
                       "location": location, "suggestion": "Saran 3.0 cm."})


def laporan(isi=ISI, margins=SALAH):
    rep = svc.analyze_docx(make_docx(isi, margins=margins), "a.docx")
    rows = group_issues(rep["issues"])
    return rep, rows, revision_view(rows, rep["sections"], {})


@pytest.mark.parametrize("masuk, label, salah, benar", [
    (("Tata Letak", "4.0 cm", "3.0 cm (±0,05 cm)", "Section 1 (Margin Kiri)"), "Margin kiri", "4 cm", "3 cm"),
    (("Tata Letak", "21.59 cm × 27.94 cm", "A4 (21.0 cm × 29.7 cm, ±0,05 cm)", "Section 1"), "Kertas", "21,59 × 27,94 cm", "A4"),
    (("Tata Letak", "2.5 cm", "3.0/2.5 cm (±0,05 cm)", "Section 2 (Margin Atas)"), "Margin atas", "2,5 cm", "3 atau 2,5 cm"),
    (("Font & Spasi", "Spasi baris: 1.5 spasi", "2 spasi (isi utama)"), "Spasi baris", "1,5 spasi", "2 spasi"),
    (("Font & Spasi", "Jenis font: Calibri", "Times New Roman / Roman / Arial"), "Jenis font", "Calibri", "Times New Roman, Roman atau Arial"),
    (("Typo KBBI", "'praktek'", "'praktik' (Baku KBBI)"), "", "praktek", "praktik"),
    (("Typo KBBI", "'mahasiwa' (indikasi typo)", "Kemungkinan: 'mahasiswa'"), "", "mahasiwa", "mahasiswa"),
    (("Istilah Asing", "'web server' (belum dicetak miring)", "*web server* (Cetak Miring / Italic)"), "", "web server", "web server"),
    (("Typo KBBI", "pola baru 10.0", "lain"), "", "pola baru 10", "lain"),
])
def test_koreksi(masuk, label, salah, benar):
    fix = temuan(*masuk)
    assert (fix["label"], fix["wrong"], fix["right"]) == (label, salah, benar)


def test_gambar_memakai_ukuran_asli_dan_menunjuk_ke_catatannya():
    rep, rows, view = laporan()
    fig = view["figure"]
    assert [(w["side"], w["actual"], w["std"]) for w in fig["wrong"]] == [("left", 4.0, 3.0), ("bottom", 2.0, 2.5)]
    kiri = next(r for r in rows if r["location"] == "Section 1 (Margin Kiri)")
    assert fig["wrong"][0]["n"] == kiri["n"] and fig["wrong"][0]["size"] == 1
    assert [r["fix"]["label"] for r in view["first"][:2]] == ["Margin kiri", "Margin bawah"]


def test_gambar_tahan_data_lama_dan_ukuran_aneh():
    dasar = {"section": 1, "paper": "21.0 x 29.7 cm", "paper_ok": True} | {
        f"{s}_{k}": v for s in ("left", "right", "top", "bottom") for k, v in (("cm", 2.5), ("ok", True))}
    assert page_figure([], []) is None and page_figure([dasar | {"paper": "?"}], []) is None
    lama = page_figure([dasar | {"left_cm": 4, "left_ok": False}], [])  # tanpa "std"
    assert lama["wrong"][0]["std"] is None and lama["wrong"][0]["size"] == 0
    aneh = page_figure([dasar | {"left_cm": 90, "left_ok": False, "top_cm": -3, "top_ok": False,
                                 "std": {"left": [3.0], "top": [2.5]}}], [])
    assert aneh["margins"]["left"] < 10 and aneh["margins"]["top"] == 0
    lanskap = page_figure([dasar | {"top_ok": False, "std": {"top": [3.0, 2.5]}}], [])
    assert lanskap["wrong"][0]["std"] == 3.0  # bukan "2,5 cm seharusnya 2,5 cm"
    # Section yang bermasalah didahulukan
    assert page_figure([dasar, dasar | {"section": 2, "right_ok": False}], [])["section"] == 2


def test_kutipan_satu_paragraf_disambung_tanpa_mengubah_teks():
    kalimat = "Pada praktek di lapangan, banyak mahasiwa masih bingung melakukan analisa terhadap sistim administrasi magang sehingga memicu resiko kesalahan berkas."
    _, rows, _ = laporan(["BAB I PENDAHULUAN", kalimat])
    para = [p for p in page_excerpts(rows) if any(s["n"] for part in p["parts"] for s in part["segments"])]
    assert len(para) == 1 and len(para[0]["parts"]) == 1
    segmen = para[0]["parts"][0]["segments"]
    assert "".join(s["text"] for s in segmen) == kalimat
    assert [s["text"] for s in segmen if s["n"]] == ["praktek", "mahasiwa", "analisa", "sistim", "resiko"]


@pytest.fixture()
def mahasiswa(new_client):
    c = new_client()
    if not register_user(c, "uji.revisi@student.kwikkiangie.ac.id", "66130001").headers.get("HX-Redirect"):
        c.post("/api/auth/login", data={"email": "uji.revisi@student.kwikkiangie.ac.id", "password": "Rahasia123"})
    return c


def test_dashboard_dari_kosong_sampai_ada_hasil(mahasiswa):
    awal = mahasiswa.get("/dashboard").text
    assert "periksa naskah pertama Anda" in awal and "isi-standar" in awal
    r = mahasiswa.post("/api/checker/analyze", files={"file": ("uji<b>.docx", make_docx(ISI, margins=SALAH), "x")})
    url = r.headers["HX-Push-Url"]
    doc = html.fromstring(mahasiswa.get("/dashboard").text)
    assert "belum siap cetak" in doc.xpath("//h1")[0].text_content()
    pertama = doc.xpath("//ol[contains(@class,'dahulu')]/li")
    assert "Margin kiri 4 cm 3 cm" in re.sub(r"\s+", " ", pertama[0].text_content())
    assert doc.xpath(f"//a[@href='{url}']") and "uji<b>.docx" in doc.text_content()


def test_tiap_tanda_di_gambar_punya_catatan(mahasiswa):
    r = mahasiswa.post("/api/checker/analyze", files={"file": ("uji.docx", make_docx(ISI, margins=SALAH), "x")})
    doc = html.fromstring(r.text)
    catatan = set(doc.xpath("//li/@data-row"))
    tanda = {n for v in doc.xpath("//*[contains(@class,'lembar')]//@data-n") for n in v.split()}
    assert tanda and tanda <= catatan
    saring = {b.get("data-saring") for b in doc.xpath("//button[@data-saring]")} - {""}
    assert saring == set(doc.xpath("//div[@data-category]/@data-category"))


def test_nama_bulan_berbahasa_indonesia():
    from datetime import datetime
    from app.templating import wib
    assert wib(datetime(2026, 12, 31, 18, 0)) == "01 Jan 2027 01:00 WIB"
    assert wib(datetime(2026, 8, 5, 1, 0)) == "05 Agu 2026 08:00 WIB"

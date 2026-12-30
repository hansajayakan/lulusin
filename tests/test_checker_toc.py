"""Checker: entri daftar isi tidak boleh dikira awal bab atau ikut diperiksa sebagai isi naskah."""
import pytest
from test_checker_findings import buat, svc

ISI = "Penelitian ini membahas pengolahan data kampus oleh mahasiswa tingkat akhir."
ENTRI = [("KATA PENGANTAR", "ii"), ("BAB I PENDAHULUAN", "1"), ("1.1 Latar Belakang", "1"),
         ("BAB II TINJAUAN PUSTAKA", "7"),
         ("2.1 Pengertian Machine Learning dan Database Management System pada Kampus", "7"),
         ("DAFTAR PUSTAKA", "40"), ("LAMPIRAN Source Code Website", "41")]


def daftar_isi(pemisah):
    return ["DAFTAR ISI"] + [judul + pemisah + hal for judul, hal in ENTRI]


def periksa_naskah(isi):
    return svc.analyze_docx(buat(isi), "uji.docx")


@pytest.mark.parametrize("pemisah", [" ........ ", "\t", " … ", " "])
def test_entri_daftar_isi_tidak_diperiksa(pemisah):
    rep = periksa_naskah(daftar_isi(pemisah) + ["BAB I PENDAHULUAN", ISI])
    assert rep["issues"] == [] and rep["body_detected"]


@pytest.mark.parametrize("pemisah", [" ........ ", "\t", " "])
def test_daftar_isi_saja_bukan_isi_naskah(pemisah):
    assert not periksa_naskah(daftar_isi(pemisah) + [ISI])["body_detected"]


def test_bab_tanpa_nomor_halaman_di_daftar_isi():
    rep = periksa_naskah(["DAFTAR ISI", "BAB I PENDAHULUAN", "1.1 Framework Website\t1", "BAB II HASIL",
                          "2.1 Database Kampus\t5", "BAB I PENDAHULUAN", ISI])
    assert rep["issues"] == [] and rep["body_detected"]


def test_daftar_isi_dengan_judul_tak_dikenali():
    rep = periksa_naskah(["ISI LAPORAN", "BAB I PENDAHULUAN\t1", "1.1 Framework Website\t1", "BAB I PENDAHULUAN", ISI])
    assert rep["issues"] == [] and rep["body_detected"]


@pytest.mark.parametrize("judul", [["BAB I PENDAHULUAN"], ["BAB I", "PENDAHULUAN"], ["BAB I\tPENDAHULUAN"],
                                   ["BAB I INDUSTRI 4.0"], ["BAB I BAGIAN I"]])
def test_isi_setelah_daftar_isi_tetap_diperiksa(judul):
    rep = periksa_naskah(daftar_isi("\t") + judul + ["Penulis memakai framework kampus untuk mengolah data."])
    assert rep["body_detected"]
    assert [i["found_value"].split("'")[1] for i in rep["issues"]] == ["framework"]
    assert rep["issues"][0]["location"].startswith("BAB I")


def test_teks_bertab_angka_di_isi_tetap_diperiksa():
    rep = periksa_naskah(["BAB I PENDAHULUAN", "Jumlah framework yang dipakai kampus\t5"])
    assert [i["category"] for i in rep["issues"]] == ["Istilah Asing"]


def test_kata_pengantar_sesudah_daftar_isi_tetap_diperiksa():
    rep = periksa_naskah(daftar_isi("\t") + ["KATA PENGANTAR", "Penulis memakai framework kampus untuk mengolah data."])
    assert rep["italic_issues"] == 1

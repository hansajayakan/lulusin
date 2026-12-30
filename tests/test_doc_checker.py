import pytest
from conftest import make_docx
from app.services.doc_checker_service import doc_checker_service as svc


def flagged(paragraphs, category="Istilah Asing", **kw):
    rep = svc.analyze_docx(make_docx(paragraphs, **kw), "uji.docx")
    return [i["found_value"] for i in rep["issues"] if i["category"] == category], rep


@pytest.mark.parametrize("word", ["Supervisor", "supervisor", "server", "token", "folder", "input", "survei"])
def test_kata_serapan_kbbi_tidak_wajib_italic(word):
    found, _ = flagged([f"Dalam proses magang ini {word} memegang peranan penting bagi mahasiswa yang bersangkutan."])
    assert found == [], found


@pytest.mark.parametrize("word", ["software", "website", "framework", "database", "cookie", "chatbot"])
def test_istilah_asing_non_kbbi_tetap_wajib_italic(word):
    found, _ = flagged([f"Penelitian ini membahas {word} yang digunakan oleh mahasiswa di lingkungan kampus."])
    assert any(word in f for f in found), found


def test_email_tetap_asing_karena_makna_kbbi_berbeda():
    found, _ = flagged(["Mahasiswa mengirim email kepada dosen pembimbing untuk meminta jadwal bimbingan."])
    assert any("email" in f for f in found)


def test_istilah_asing_yang_sudah_italic_tidak_ditandai():
    found, _ = flagged([[("Sistem ini memakai ", False), ("framework", True), (" modern untuk membangun aplikasi web kampus.", False)]])
    assert found == []


def test_frasa_asing_digabung():
    found, _ = flagged(["Metode Software Development Life Cycle digunakan dalam pengembangan sistem informasi ini."])
    assert any("Software Development Life Cycle" in f for f in found), found


def test_supervisor_bukan_typo():
    found, _ = flagged(["Supervisor dan penyelia magang memberikan penilaian kepada mahasiswa secara berkala."], category="Typo KBBI")
    assert found == []


def test_typo_tetap_terdeteksi():
    found, _ = flagged(["Penelitain ini membahas apliaksi berbasis web untuk mahasiswa yang sedang menyusun skripsi."], category="Typo KBBI")
    joined = " ".join(found).lower()
    assert "apliaksi" in joined and "penelitain" in joined


def test_kata_tidak_baku_survey():
    found, _ = flagged(["Peneliti melakukan survey kepada mahasiswa yang sedang menjalani magang tahun ini."], category="Typo KBBI")
    assert any("survey" in f for f in found)


def test_halaman_lanskap_a4_tidak_dianggap_salah_kertas():
    _, rep = flagged(["Tabel lebar diletakkan pada halaman lanskap agar mudah dibaca oleh pembimbing."],
                     landscape=True, margins={"left": 2.5, "right": 2.5, "top": 3, "bottom": 2.5})
    assert rep["layout_issues"] == 0, rep["issues"]


def test_margin_salah_terdeteksi():
    _, rep = flagged(["Isi paragraf."], margins={"left": 2.54, "right": 2.0, "top": 2.54, "bottom": 2.54})
    assert rep["layout_issues"] == 2  # kiri (2,54 vs 3) dan kanan (2,0 vs 2,5); 2,54 vs 2,5 masih dalam toleransi


def test_sel_tabel_gabungan_tidak_menghasilkan_temuan_ganda():
    _, rep = flagged(["Paragraf pembuka."], table_rows=[["Data dikirim melalui website kampus", "x"], ["a", "b"]])
    web = [i for i in rep["issues"] if "website" in i["found_value"]]
    assert len(web) == 1, web


def test_kata_serapan_di_dalam_frasa_asing_ikut_ditandai():
    found, _ = flagged(["Protokol Asynchronous Server Gateway Interface dipakai oleh FastAPI untuk melayani permintaan."])
    assert any("Asynchronous Server Gateway Interface" in f for f in found), found


def test_kata_baku_kbbi_tidak_dianggap_tidak_baku():
    found, _ = flagged(["Kondisi ini menimbulkan kerugian moril maupun materiil dan perbedaan yang mencolok bagi mahasiswa."], category="Typo KBBI")
    assert found == [], found


def istilah_asing(teks):
    _, rep = flagged([teks])
    return [i["found_value"].split("'")[1] for i in rep["issues"] if i["category"] == "Istilah Asing"]


@pytest.mark.parametrize("nama", [
    "Visual Studio Code", "Google Cloud Platform", "Power Query", "Amazon Web Services", "Orange Data Mining",
    "Microsoft SQL Server", "Google Analytics",
])
def test_nama_produk_tidak_wajib_italic(nama):
    assert istilah_asing(f"Penulis memakai {nama} untuk mengolah data.") == []


def test_kata_umum_di_luar_nama_produk_tetap_ditandai():
    assert istilah_asing("Penulis memakai Visual Studio Code untuk menulis code program.") == ["code"]
    assert istilah_asing("Hasil power query disimpan.") == ["query"]  # huruf kecil: bukan nama
    assert istilah_asing("Penulis memakai Power Query database kampus.") == ["database"]


@pytest.mark.parametrize("teks,istilah", [
    ("Pengujian memakai Black Box Testing pada aplikasi.", "Black Box"),
    ("Pengujian memakai metode white box pada aplikasi.", "white box"),
    ("Data dibersihkan pada tahap preprocessing lebih dulu.", "preprocessing"),
    ("Aplikasi ini dipakai oleh customer setiap hari.", "customer"),
])
def test_istilah_asing_yang_dulu_terlewat(teks, istilah):
    assert istilah_asing(teks) == [istilah]


def test_kata_kbbi_dan_nama_orang_tidak_ikut_ditandai():
    assert istilah_asing("Menurut White dan Black, testing serta survei dilakukan oleh tester.") == []


def test_daftar_istilah_asing_tidak_memuat_kata_kbbi_baru():
    """Istilah yang juga ada di KBBI hanya boleh ditandai bila sengaja dikecualikan."""
    from app.services.doc_checker_service import FOREIGN_DESPITE_KBBI
    svc.load_dictionaries()
    ditandai = {w for w in svc.foreign_terms if svc._is_foreign_candidate(w)}
    assert ditandai & svc.kbbi_lemmas <= FOREIGN_DESPITE_KBBI

import io

import pytest
from conftest import make_docx
from docx import Document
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
    assert istilah_asing("Hasil power query disimpan.") == ["power query"]  # huruf kecil: bukan nama
    assert istilah_asing("Penulis memakai Power Query database kampus.") == ["database"]


@pytest.mark.parametrize("teks,istilah", [
    ("Pengujian memakai Black Box Testing pada aplikasi.", "Black Box"),
    ("Pengujian memakai metode white box pada aplikasi.", "white box"),
    ("Data dibersihkan pada tahap preprocessing lebih dulu.", "preprocessing"),
    ("Aplikasi ini dipakai oleh customer setiap hari.", "customer"),
    ("Aplikasi menilai Body Condition Score pada anjing.", "Body Condition Score"),
    ("Hasilnya ditampilkan pada Dashboard milik kampus.", "Dashboard"),
    ("Tahap berikutnya adalah Pooling pada citra.", "Pooling"),
    ("Penulis membuat Tableau dashboard untuk kampus.", "dashboard"),
    ("Nilai condition dicatat setiap minggu oleh pemilik.", "condition"),
    ("Tahap ini memakai object detection pada gambar.", "object detection"),
    ("Gejala awal berupa fungal infection pada kulit.", "fungal infection"),
    ("Judulnya Early Diagnosis of Canine Skin pada anjing.", "Early Diagnosis of Canine Skin"),
    ("Sistem memakai pendekatan image-based untuk menilai.", "image-based"),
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


@pytest.mark.parametrize("teks", [
    "Penelitian Brown (2020) dan Street et al. (2021) membahas hal serupa.",
    "Terima kasih kepada Grace Wijaya dan Mark atas bantuannya.",
    "Data diambil dari Stanford University dan University of Oxford di New York.",
    "Kesalahan dihitung dengan rumus =AVERAGE() pada kolom J dan AVERAGE(K15:K20) pada kolom K.",
    "Metode yang dipakai adalah BI dan Tableau untuk mengolah data.",
    "Analisis Pengambilan Keputusan Penjualan Ozone Grafika Menggunakan Microsoft Power BI.",
    "Berkas dataset.csv dan index.html dibuka lewat https://example.com/dashboard setiap hari.",
    "Pesanan masuk lewat Grab dan rapat dilakukan di Zoom setiap pekan.",
    "Penulis menyelesaikan perancangan basis data, antarmuka, serta pengujian sistem dengan baik.",
])
def test_nama_dan_kalimat_indonesia_tidak_ditandai_kosakata_inggris(teks):
    assert istilah_asing(teks) == []


def test_kosakata_inggris_tidak_memuat_kata_kbbi():
    svc.load_dictionaries()
    assert len(svc.english_words) > 50_000
    assert not svc.english_words & svc.kbbi_lemmas
    assert not svc.english_words & set(svc.nonstandard_map)


def test_miring_lewat_gaya_huruf_word_dikenali():
    """Gaya "Emphasis" membuat teks miring tanpa penanda langsung di huruf."""
    d = Document()
    d.add_paragraph("BAB I PENDAHULUAN")
    p = d.add_paragraph("Penelitian ini memakai ")
    p.add_run("machine learning", style="Emphasis")
    p.add_run(" dan deployment pada server kampus.")
    buf = io.BytesIO()
    d.save(buf)
    temuan = [i["found_value"] for i in svc.analyze_docx(buf.getvalue(), "a.docx")["issues"] if i["category"] == "Istilah Asing"]
    assert [t.split("'")[1] for t in temuan] == ["deployment"]


def istilah_dokumen(*paragraf):
    temuan, _ = flagged(["BAB I PENDAHULUAN", *paragraf])
    return [t.split("'")[1] for t in temuan]


@pytest.mark.parametrize("kalimat", [
    "Penelitian dilakukan di Toko Happy Garden yang menjual tanaman hias.",
    "Data penjualan diperoleh dari PT Global Shipping Solutions selama satu tahun.",
    "Penulis mewawancarai Bapak Rich Carpenter selaku pemilik usaha tersebut.",
    "Pesanan dikirim oleh Golden Harvest Tbk ke seluruh wilayah kota.",
    "Mahasiswa memakai aplikasi Happy Harvest untuk mencatat hasil panen.",
])
def test_nama_dikenali_dari_kata_di_depannya(kalimat):
    assert istilah_dokumen(kalimat) == []


def test_nama_yang_sudah_dikenali_berlaku_di_seluruh_dokumen():
    assert istilah_dokumen(
        "Pada awalnya Happy Garden hanya mencatat penjualan di buku tulis.",
        "Penelitian ini dilakukan di Toko Happy Garden Menggunakan Dashboard penjualan.",
    ) == ["Dashboard"]


def test_kata_yang_juga_ditulis_huruf_kecil_adalah_istilah():
    assert istilah_dokumen("Tahap berikutnya adalah Shuffle pada data latih.") == []
    assert istilah_dokumen(
        "Tahap berikutnya adalah Shuffle pada data latih.",
        "Proses shuffle mengacak urutan data sebelum dipakai.",
    ) == ["Shuffle", "shuffle"]


@pytest.mark.parametrize("kalimat,istilah", [
    ("Penulis membuat Aplikasi Mobile Learning untuk siswa kelas satu.", "Mobile Learning"),
    ("Toko Online milik kampus melayani mahasiswa setiap hari.", "Online"),
    ("Penulis merancang aplikasi Image Recognition untuk kampus.", "Image Recognition"),
])
def test_istilah_setelah_kata_penunjuk_tetap_ditandai(kalimat, istilah):
    assert istilah_dokumen(kalimat) == [istilah]

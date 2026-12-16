"""
Generator sampel file .docx (Valid & Invalid) untuk pengujian Black-Box & Confusion Matrix Bab IV.
Jalankan: python scripts/generate_sample_docx.py
"""
from pathlib import Path
from docx import Document
from docx.shared import Cm, Pt

OUT_DIR = Path(__file__).resolve().parent.parent / "sample_docs"
OUT_DIR.mkdir(exist_ok=True)


def build_valid_skripsi():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(2.5)
    sec.top_margin = Cm(2.5)
    sec.bottom_margin = Cm(2.5)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style.paragraph_format.line_spacing = 2.0

    h = doc.add_paragraph("BAB I PENDAHULUAN")
    h.runs[0].bold = True

    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 2.0
    p.add_run(
        "Penelitian ini merancang sistem cerdas berbasis web untuk mendukung proses administrasi magang "
        "dan tugas akhir mahasiswa dengan memanfaatkan arsitektur "
    )
    r_it1 = p.add_run("Retrieval-Augmented Generation")
    r_it1.italic = True
    p.add_run(" serta modul validasi dokumen menggunakan pustaka ")
    r_it2 = p.add_run("python-docx")
    r_it2.italic = True
    p.add_run(" secara akurat dan terstruktur.")

    path = OUT_DIR / "contoh_skripsi_VALID_ibikkg.docx"
    doc.save(path)
    print("Berhasil membuat:", path)


def build_invalid_skripsi():
    doc = Document()
    sec = doc.sections[0]
    # Sengaja salah: ukuran Letter & margin salah
    sec.page_width = Cm(21.59)
    sec.page_height = Cm(27.94)
    sec.left_margin = Cm(4.0)
    sec.right_margin = Cm(3.0)
    sec.top_margin = Cm(3.0)
    sec.bottom_margin = Cm(2.0)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = 1.15

    doc.add_paragraph("BAB I PENDAHULUAN")

    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(
        "Pada praktek dilapangan, banyak mahasiwa masih bingung melakukan analisa terhadap sistim administrasi "
        "magang sehingga memicu resiko kesalahan. Oleh karena itu diperlukan framework backend dan database "
        "yang responsip agar proses debugging dan deployment berjalan lancar tanpa typo serta format softcover "
        "sesuai standart kampus."
    )
    run.font.name = "Calibri"
    run.font.size = Pt(11)

    path = OUT_DIR / "contoh_skripsi_INVALID_uji.docx"
    doc.save(path)
    print("Berhasil membuat:", path)


if __name__ == "__main__":
    build_valid_skripsi()
    build_invalid_skripsi()

"""Tombol "Ini nama, abaikan": nama hilang dari seluruh hasil, bisa dibatalkan, dan diingat di pemeriksaan berikutnya."""
import html
import io
import json
import re

from docx import Document
from docx.shared import Cm
from test_naskah_lengkap import data_naskah, mahasiswa, unggah

from app.database import SessionLocal
from app.models import DocumentCheck
from app.services.ignored_names_service import add_name, covers


def dokumen(*kalimat):
    d = Document()
    s = d.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin, s.right_margin, s.top_margin, s.bottom_margin = Cm(3), Cm(2.5), Cm(2.5), Cm(2.5)
    d.add_paragraph("BAB I PENDAHULUAN")
    for k in kalimat:
        d.add_paragraph(k)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


NASKAH = dokumen(
    "Penelitian ini membahas Happy Garden sebagai tempat penelitian selama satu semester.",
    "Data penjualan diolah dengan software oleh mahasiswa di kampus.",
    "Pemilik menjelaskan bahwa Happy Garden sudah berdiri sejak lama di Jakarta.",
)


def id_hasil(r):
    return int(r.headers["HX-Push-Url"].rsplit("/", 1)[1])


def tekan(c, cid, istilah, abaikan=True, baris=0):
    return c.post(f"/api/checker/result/{cid}/nama", data={"istilah": istilah, "abaikan": abaikan, "baris": baris})


def baris_miring(teks):
    """{nomor baris: istilah} dari tombol yang tampil."""
    nilai = [json.loads(html.unescape(v)) for v in re.findall(r'hx-vals="([^"]*)"', teks)]
    return {v["baris"]: v["istilah"] for v in nilai if v["abaikan"]}


def angka(cid):
    with SessionLocal() as db:
        r = db.get(DocumentCheck, cid)
        return r.total_issues, r.italic_issues, r.compliance_score


def test_satu_klik_menghapus_semua_kemunculan_dan_bisa_dibatalkan(new_client):
    c = mahasiswa(new_client, "33230001")
    r = unggah(c, NASKAH)
    cid, awal = id_hasil(r), baris_miring(r.text)
    assert sorted(awal.values()) == ["Happy Garden", "Happy Garden", "software"]
    total, miring, skor = angka(cid)
    n = next(k for k, v in awal.items() if v == "Happy Garden")

    r2 = tekan(c, cid, "Happy Garden", baris=n)
    assert r2.status_code == 200 and "HX-Push-Url" not in r2.headers
    assert list(baris_miring(r2.text).values()) == ["software"]
    assert r2.text.count("data-batal>") == 1 and "1 nama diabaikan" in r2.text
    assert angka(cid) == (total - 2, miring - 2, skor + 2)
    assert f"{total - 2} catatan revisi" in r2.text
    # Nomor baris dan tanda di naskah tidak bergeser, supaya naskah tidak perlu digambar ulang
    assert baris_miring(r2.text).items() <= awal.items()
    assert data_naskah(r2.text) == data_naskah(r.text)
    # Refresh, riwayat, dan CSV sama; tempat Batalkan sementara sudah tidak ada
    ulang = c.get(f"/checker/{cid}").text
    assert "data-batal>" not in ulang and "1 nama diabaikan" in ulang and f"{total - 2} temuan, skor" in ulang
    csv = c.get(f"/api/checker/export/{cid}").text
    assert "'Happy Garden' (belum" not in csv and "'software' (belum" in csv

    r3 = tekan(c, cid, "Happy Garden", abaikan=False)
    assert baris_miring(r3.text) == awal and "nama diabaikan" not in r3.text
    assert angka(cid) == (total, miring, skor)


def test_diingat_di_pemeriksaan_berikutnya_walau_diselingi_dokumen_lain(new_client):
    c = mahasiswa(new_client, "33230002")
    tekan(c, id_hasil(unggah(c, NASKAH)), "Happy Garden")
    lain = unggah(c, dokumen("Data penjualan diolah dengan software oleh mahasiswa."))
    assert "nama diabaikan" not in lain.text  # tidak ada di dokumen ini, jadi tidak disebut
    baru = unggah(c, NASKAH)
    assert list(baris_miring(baru.text).values()) == ["software"] and "1 nama diabaikan" in baru.text
    tekan(c, id_hasil(baru), "Happy Garden", abaikan=False)
    assert "Happy Garden" in baris_miring(unggah(c, NASKAH).text).values()


def test_menekan_di_hasil_lama_tetap_diingat(new_client):
    c = mahasiswa(new_client, "33230003")
    lama, baru = id_hasil(unggah(c, NASKAH)), id_hasil(unggah(c, NASKAH))
    tekan(c, lama, "Happy Garden")
    assert angka(lama) == angka(baru)
    assert "Happy Garden" not in baris_miring(unggah(c, NASKAH).text).values()


def test_milik_orang_lain_dan_istilah_sembarang_ditolak(new_client):
    c, lain = mahasiswa(new_client, "33230004"), mahasiswa(new_client, "33230005")
    cid = id_hasil(unggah(c, NASKAH))
    sebelum = angka(cid)
    assert tekan(lain, cid, "Happy Garden").status_code == 404
    assert tekan(c, cid, "tidak ada").status_code == 404
    assert tekan(c, 2**40, "Happy Garden").status_code == 404
    assert c.post(f"/api/checker/result/{cid}/nama", data={"istilah": "Happy Garden"},
                  headers={"Origin": "https://jahat.example"}).status_code == 403
    assert angka(cid) == sebelum
    # Daftar milik satu akun tidak memengaruhi akun lain
    tekan(c, cid, "Happy Garden")
    assert "Happy Garden" in baris_miring(unggah(lain, NASKAH).text).values()


def test_hasil_versi_lama_tanpa_ringkasan_tetap_bisa(new_client):
    c = mahasiswa(new_client, "33230006")
    cid = id_hasil(unggah(c, NASKAH))
    with SessionLocal() as db:
        db.get(DocumentCheck, cid).summary_json = None
        db.commit()
    r = tekan(c, cid, "Happy Garden")
    assert r.status_code == 200 and "Happy Garden" not in baris_miring(r.text).values()


def test_nama_kapital_tidak_menyembunyikan_kata_biasa():
    assert covers("Ozone", "Ozone") and covers("Ozone", "OZONE") and not covers("Ozone", "ozone")
    assert covers("ozone", "Ozone") and not covers("Garden", "Happy Garden")
    assert add_name(["Ozone", "Tableau"], "ozone") == ["Tableau", "ozone"]
    assert len(add_name([f"N{i}" for i in range(300)], "baru")) == 300

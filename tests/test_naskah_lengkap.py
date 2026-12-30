"""Naskah lengkap di browser: letak temuan yang dikirim server harus menunjuk paragraf yang benar."""
import html
import io
import json
import re
import zlib

from conftest import register_user
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm

from app.database import SessionLocal
from app.models import DocumentCheck
from app.services.doc_checker_service import doc_checker_service as svc


def naskah():
    d = Document()
    s = d.sections[0]
    s.page_width, s.page_height = Cm(21), Cm(29.7)
    s.left_margin, s.right_margin, s.top_margin, s.bottom_margin = Cm(4), Cm(2.5), Cm(2.5), Cm(2.5)
    d.add_paragraph("BAB I PENDAHULUAN")
    d.add_paragraph("")
    tabel = d.add_table(2, 2)
    tabel.cell(1, 0).text = "Hasil praktek lapangan"
    d.add_paragraph("Data praktek diolah dengan software oleh mahasiswa di kampus selama satu semester penuh.")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def paragraf(raw):
    return ["".join(t.text or "" for t in p.iter(qn("w:t"))) for p in Document(io.BytesIO(raw)).element.body.iter(qn("w:p"))]


def unggah(c, raw):
    return c.post("/api/checker/analyze", data={"doc_type": "skripsi"}, files={"file": ("naskah.docx", raw)})


def data_naskah(teks):
    return json.loads(html.unescape(re.search(r'data-naskah="([^"]*)"', teks)[1]))


def mahasiswa(new_client, nim):
    c = new_client()
    register_user(c, f"n{nim}@student.kwikkiangie.ac.id", nim)
    return c


def test_setiap_temuan_menunjuk_paragraf_yang_memuatnya():
    raw = naskah()
    teks = paragraf(raw)
    temuan = [i for i in svc.analyze_docx(raw, "a.docx")["issues"] if i["category"] != "Tata Letak"]
    assert {i["anchor"] for i in temuan} == {4, 6}  # sel tabel (baris 2, kolom 1) dan paragraf setelah tabel
    for i in temuan:
        kata = re.match(r"'(.+?)'", i["found_value"])
        assert not kata or kata[1] in teks[i["anchor"]]


def test_petunjuk_naskah_dikirim_tanpa_isi_dokumen(new_client):
    c, raw = mahasiswa(new_client, "33220001"), naskah()
    r = unggah(c, raw)
    data = data_naskah(r.text)
    assert data["file"] == {"size": len(raw), "crc": zlib.crc32(raw)}
    assert {(m["word"], m["p"], m["italic"]) for m in data["marks"] if m["word"]} == {
        ("praktek", 4, False), ("praktek", 6, False), ("software", 6, True)}
    baris = set(re.findall(r'data-row="(\d+)"', r.text))
    assert {str(m["n"]) for m in data["marks"]} <= baris
    kiri = data["sections"][0]["wrong"][0]
    assert (kiri["side"], kiri["actual"], kiri["std"]) == ("left", 4.0, 3.0) and str(kiri["n"]) in baris
    # Riwayat memberi petunjuk yang sama, dan yang tersimpan hanya nomor paragraf
    url = r.headers["HX-Push-Url"]
    assert data_naskah(c.get(url).text) == data
    with SessionLocal() as db:
        ringkasan = db.get(DocumentCheck, int(url.rsplit("/", 1)[1])).summary_json
    assert "diolah" not in ringkasan


def test_hasil_versi_lama_tetap_terbuka_tanpa_naskah_lengkap(new_client):
    c = mahasiswa(new_client, "33220002")
    url = unggah(c, naskah()).headers["HX-Push-Url"]
    with SessionLocal() as db:
        row = db.get(DocumentCheck, int(url.rsplit("/", 1)[1]))
        lama = json.loads(row.summary_json)
        del lama["anchors"], lama["file"]
        row.summary_json = json.dumps(lama)
        db.commit()
    r = c.get(url)
    assert r.status_code == 200 and "data-naskah=" not in r.text and 'class="gambar-ringkas"' in r.text
    assert "Naskah lengkap belum tersedia" in r.text


def test_pustaka_naskah_tersedia_lokal(client):
    skrip = client.get("/static/js/naskah.js").text
    for src in re.findall(r"'(/static/vendor/[^']+)'", skrip):
        assert client.get(src).status_code == 200, src
    for nama in ("naskah.js", "naskah-word.js"):
        isi = client.get(f"/static/js/{nama}").text
        assert "http://" not in re.sub(r"http://schemas\S+", "", isi) and "https://" not in isi


def test_huruf_naskah_tersedia_lokal(client):
    """HP tanpa Times New Roman memakai Tinos dari server sendiri, termasuk huruf miringnya."""
    css = client.get("/static/css/naskah.css").text
    berkas = re.findall(r'"Times New Roman";[^}]*url\("\.\./(fonts/[^"]+)"\)', css)
    assert len(berkas) == 4
    for f in berkas:
        assert client.get(f"/static/{f}").status_code == 200, f

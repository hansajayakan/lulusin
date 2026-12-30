"""Halaman Cara kerja, bahasa tanpa jargon (F12, F18), dan kontras teks (F27)."""
import re
from pathlib import Path

import pytest
from conftest import make_docx, register_user
from lxml import html
from test_accessibility import tanpa_nama

from app.services.doc_checker_service import SCORE_RULES
from app.templating import angka

JARGON = re.compile(r"\bRAG\b|Cosine|\bXML\b|Twips|\bEMU\b|python-docx|\bNLP\b|\bLLM\b|semantik|halusinasi|\d ms\b")


def teks(page):
    doc = html.fromstring(page)
    for e in doc.xpath("//script | //style"):
        e.drop_tree()
    return doc.text_content()


@pytest.fixture()
def mahasiswa(new_client):
    c = new_client()
    if not register_user(c, "uji.jargon@student.kwikkiangie.ac.id", "66120002").headers.get("HX-Redirect"):
        c.post("/api/auth/login", data={"email": "uji.jargon@student.kwikkiangie.ac.id", "password": "Rahasia123"})
    return c


def test_cara_kerja_terbuka_dengan_dan_tanpa_login(new_client, mahasiswa):
    for c in (new_client(), mahasiswa):
        r = c.get("/cara-kerja")
        assert r.status_code == 200 and tanpa_nama(r.text) == []
        assert "Cosine Similarity" in r.text and "Twips" in r.text  # metode skripsi tetap terlihat di sini
    assert "Kembali ke halaman masuk" in new_client().get("/cara-kerja").text


def test_tabel_skor_sama_dengan_aturan_pemeriksa(new_client):
    doc = html.fromstring(new_client().get("/cara-kerja").text)
    baris = [[c.text_content().strip() for c in tr] for tr in doc.xpath("//section[@id='skor']//tbody/tr")]
    assert baris == [[label, angka(top), angka(cut)] for _, label, top, cut in SCORE_RULES]


@pytest.mark.parametrize("path", ["/dashboard", "/chatbot", "/checker"])
def test_halaman_mahasiswa_tanpa_jargon_dan_menautkan_cara_kerja(mahasiswa, path):
    page = mahasiswa.get(path).text
    assert JARGON.findall(teks(page)) == [] and 'href="/cara-kerja' in page


def test_login_jawaban_dan_hasil_tanpa_jargon(new_client, mahasiswa):
    assert JARGON.findall(teks(new_client().get("/login").text)) == []
    r = mahasiswa.post("/api/chat/send", data={"message": "Apa syarat pendaftaran sidang skripsi?", "topic_scope": "skripsi"},
                       headers={"HX-Request": "true"})
    assert "Diambil dari:" in r.text
    kepala = html.fromstring(f"<div>{r.text}</div>")
    for isi in kepala.xpath("//*[contains(@class, 'md-raw')]"):
        isi.drop_tree()  # isi pedoman sendiri tidak dinilai
    assert JARGON.findall(kepala.text_content()) == [] and "%" not in kepala.text_content()
    r = mahasiswa.post("/api/checker/analyze", data={"doc_type": "skripsi"},
                       files={"file": ("a.docx", make_docx(["Paragraf uji."]), "x")})
    assert JARGON.findall(teks(r.text)) == [] and "/cara-kerja#skor" in r.text


def test_abu_abu_pucat_tidak_dipakai():
    for path in (Path(__file__).parent.parent / "app" / "templates").rglob("*.html"):
        assert "text-slate-400" not in path.read_text(encoding="utf-8"), path.name

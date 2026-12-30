"""Aksesibilitas: label isian (F32), pesan yang dibacakan (F29), dan fokus radio (F30)."""
import pytest
from conftest import register_user
from lxml import html
from test_admin import db

from app.models import FormatProfile, User

HALAMAN_ADMIN = ["/admin", "/admin/guidelines", "/admin/formats", "/admin/users", "/admin/sessions", "/admin/audit"]


def tanpa_nama(teks):
    """Isian yang tidak punya nama bagi pembaca layar, serta id ganda dan rujukan yang putus."""
    doc = html.fromstring(teks)
    ids = [e.get("id") for e in doc.iter() if isinstance(e.tag, str) and e.get("id")]
    masalah = [f"id ganda: {i}" for i in set(ids) if ids.count(i) > 1]
    for label in doc.iter("label"):
        if label.get("for") and label.get("for") not in ids:
            masalah.append(f"label ke id yang tidak ada: {label.get('for')}")
    for e in doc.xpath("//*[@aria-describedby]"):
        if e.get("aria-describedby") not in ids:
            masalah.append(f"keterangan tidak ada: {e.get('aria-describedby')}")
    untuk = {x.get("for") for x in doc.iter("label")}
    for e in doc.xpath("//input[not(@type='hidden')] | //select | //textarea"):
        dibungkus = any(a.tag == "label" for a in e.iterancestors())
        if not (e.get("aria-label") or e.get("id") in untuk - {None} or dibungkus):
            masalah.append(f"tanpa label: {e.tag} {e.get('name')}")
    return masalah


@pytest.fixture()
def mahasiswa(new_client):
    c = new_client()
    if not register_user(c, "uji.a11y@student.kwikkiangie.ac.id", "66120001").headers.get("HX-Redirect"):
        c.post("/api/auth/login", data={"email": "uji.a11y@student.kwikkiangie.ac.id", "password": "Rahasia123"})
    return c


def test_isian_login_berlabel(new_client):
    page = new_client().get("/login").text
    assert tanpa_nama(page) == []
    assert html.fromstring(page).get_element_by_id("auth-alert").get("role") == "alert"


@pytest.mark.parametrize("path", ["/dashboard", "/chatbot", "/checker"])
def test_isian_mahasiswa_berlabel(mahasiswa, path):
    assert tanpa_nama(mahasiswa.get(path).text) == []


@pytest.mark.parametrize("path", HALAMAN_ADMIN)
def test_isian_admin_berlabel(admin, mahasiswa, path):
    assert tanpa_nama(admin.get(path).text) == []


def test_halaman_konfirmasi_dan_form_galat_berlabel(admin, mahasiswa):
    with db() as s:
        uid = s.query(User).filter_by(nim="66120001").one().id
        pid = s.query(FormatProfile).filter_by(is_default=True).one().id
    for url, data in ((f"/admin/users/{uid}/delete", {"confirm_text": "salah"}),
                      (f"/admin/users/{uid}/role", {"role": "admin"}),
                      ("/admin/formats/save", {"profile_id": pid, "name": "x"})):
        assert tanpa_nama(admin.post(url, data=data).text) == [], url


def test_jenis_dokumen_dikelompokkan_dan_fokusnya_terlihat(mahasiswa):
    doc = html.fromstring(mahasiswa.get("/checker").text)
    for radio in doc.xpath("//input[@name='doc_type']"):
        assert "Jenis Dokumen" in radio.xpath("ancestor::fieldset/legend")[0].text
        assert "peer-focus-visible:ring-2" in radio.getnext().get("class")
    css = mahasiswa.get("/static/css/tailwind.css").text
    assert "peer-focus-visible\\:ring-2" in css


def test_pesan_hasil_admin_dan_toast_dibacakan(admin):
    for key, role in (("ok", "status"), ("err", "alert")):
        doc = html.fromstring(admin.get(f"/admin/users?{key}=Pesan+uji").text)
        pesan = doc.xpath("//*[@data-flash]")
        assert len(pesan) == 1 and pesan[0].get("role") == role and pesan[0].text.strip() == "Pesan uji"
        assert doc.get_element_by_id("toast").get("role") == "alert"

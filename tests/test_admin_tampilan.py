"""Tampilan admin dan chatbot: label untuk layar HP, pratinjau margin, dan contoh pertanyaan."""
import re

import pytest
from conftest import register_user


@pytest.mark.parametrize("path, kolom", [
    ("/admin/users", None), ("/admin/formats", ["Aturan", "Status"]),
    ("/admin/sessions", ["Mulai", "Aktivitas terakhir", "Berakhir", "IP / Perangkat", "Tindakan"]),
])
def test_tabel_admin_punya_label_kolom_untuk_hp(admin, path, kolom):
    html = admin.get(path).text
    assert 'class="tabel susun' in html
    label = set(re.findall(r'data-label="([^"]+)"', html))
    assert label and (kolom is None or set(kolom) <= label)


@pytest.mark.parametrize("path", ["", "/users", "/guidelines", "/formats", "/sessions", "/audit"])
def test_satu_tab_admin_ditandai_sebagai_halaman_ini(admin, path):
    r = admin.get(f"/admin{path}")
    assert r.status_code == 200 and r.text.count("<h1") == 1
    tab = re.findall(r'<a href="(/admin[^"]*)"[^>]*aria-current="page"', r.text)
    assert f"/admin{path}" in tab


def test_form_standar_punya_gambar_margin(admin):
    html = admin.get("/admin/formats").text
    gambar = html.split('id="pratinjau"', 1)[1]
    for sisi in ("left", "right", "top", "bottom"):
        assert f'id="f-margin_{sisi}_cm"' in html
        assert re.search(rf'class="ukur[^"]*\b{sisi}\b', gambar)


def test_chatbot_kosong_menawarkan_contoh_pertanyaan(new_client):
    mhs = new_client()
    register_user(mhs, "tampilan@student.kwikkiangie.ac.id", "33210991")
    html = mhs.get("/chatbot").text
    assert html.count("data-contoh") >= 3
    assert 'aria-controls="riwayat-obrolan"' in html and 'id="riwayat-obrolan"' in html

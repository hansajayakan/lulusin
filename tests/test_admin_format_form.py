"""Form standar format: galat tidak boleh mengosongkan isian atau keluar dari mode ubah (F23)."""
import re
import uuid

import pytest
from test_admin import db, flash

from app.models import FormatProfile

ISIAN = {
    "program_studi": "Manajemen", "description": "Buku pedoman 2025", "margin_left_cm": "4", "margin_right_cm": "3",
    "margin_top_cm": "3.25", "margin_bottom_cm": "3", "tolerance_cm": "0.1", "font_size_pt": "11",
    "line_spacing": "1.5", "fonts_skripsi": "Georgia, Arial", "fonts_magang": "Georgia",
}


def simpan(c, **ubah):
    return c.post("/admin/formats/save", data=ISIAN | ubah, follow_redirects=False)


def nilai(html, field):
    tag = next(t for t in re.findall(r"<input[^>]*>", html) if f'name="{field}"' in t)
    return re.search(r'value="([^"]*)"', tag).group(1)


@pytest.fixture()
def profil(admin):
    name = f"Profil Form {uuid.uuid4().hex[:6]}"
    assert "ditambahkan" in flash(simpan(admin, name=name), "ok")
    with db() as s:
        pid = s.query(FormatProfile).filter_by(name=name).one().id
    yield pid, name
    with db() as s:
        s.query(FormatProfile).filter_by(id=pid).delete()
        s.commit()


def test_galat_mempertahankan_isian_dan_menandai_semua_kesalahan(admin):
    r = simpan(admin, name="ab", margin_left_cm="99", font_size_pt="abc", fonts_magang=" , ")
    assert r.status_code == 422
    for field in ("name", "margin_left_cm", "font_size_pt", "fonts_magang"):
        assert f'id="err-{field}"' in r.text and f'aria-describedby="err-{field}"' in r.text
    assert "Perbaiki 4 isian" in r.text and r.text.count(" autofocus") == 1
    for field in ("description", "margin_left_cm", "margin_top_cm", "tolerance_cm", "line_spacing", "fonts_skripsi"):
        assert nilai(r.text, field) == (ISIAN | {"margin_left_cm": "99"})[field], field
    assert '<option value="Manajemen" selected>' in r.text


def test_galat_saat_mengubah_tetap_di_mode_ubah(admin, profil):
    pid, name = profil
    r = simpan(admin, profile_id=pid, name=name, line_spacing="9")
    assert r.status_code == 422 and "Ubah standar" in r.text and nilai(r.text, "profile_id") == str(pid)
    with db() as s:
        assert s.get(FormatProfile, pid).line_spacing == 1.5
    assert "diperbarui" in flash(simpan(admin, profile_id=pid, name=name, line_spacing="2,5"), "ok")  # koma desimal
    with db() as s:
        assert s.get(FormatProfile, pid).line_spacing == 2.5


def test_profil_yang_sudah_dihapus_bisa_disimpan_sebagai_baru(admin):
    r = simpan(admin, profile_id=999999, name="Profil Hilang")
    assert r.status_code == 422 and "sudah dihapus" in r.text and 'name="profile_id"' not in r.text
    assert nilai(r.text, "name") == "Profil Hilang"


@pytest.mark.parametrize("angka", ["", "nan", "inf", "-1"])
def test_angka_tidak_wajar_ditolak(admin, angka):
    r = simpan(admin, name="Profil Angka", margin_left_cm=angka)
    assert r.status_code == 422 and "Margin kiri harus berupa angka 0,5 sampai 8 cm." in r.text


def test_form_kosong_dan_mode_ubah_terisi(admin, profil):
    page = admin.get("/admin/formats").text
    assert nilai(page, "margin_left_cm") == "3" and 'min="0.5"' in page and 'max="8"' in page
    page = admin.get(f"/admin/formats?edit={profil[0]}").text
    assert nilai(page, "margin_top_cm") == "3.25" and nilai(page, "name") == profil[1]

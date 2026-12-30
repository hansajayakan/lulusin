"""Tindakan admin yang berisiko harus melewati konfirmasi di server (F6, F7, F24)."""
import re
import uuid

import pytest
from conftest import register_user
from test_admin import db, flash

from app.models import AdminAuditLog, FormatProfile, User


@pytest.fixture()
def akun(new_client):
    """Pabrik akun; mengembalikan (id, nim, email)."""
    def _buat(role="mahasiswa", name="Akun Konfirmasi"):
        nim = "77" + str(uuid.uuid4().int)[:8]
        domain = "student.kwikkiangie.ac.id" if role == "mahasiswa" else "kwikkiangie.ac.id"
        email = f"uji.konfirmasi{nim}@{domain}"
        assert register_user(new_client(), email, nim, role=role, name=name).headers.get("HX-Redirect")
        with db() as s:
            return s.query(User).filter_by(email=email).one().id, nim, email
    return _buat


def peran(uid):
    with db() as s:
        u = s.get(User, uid)
        return u.role if u else None


def kirim(c, url, **data):
    return c.post(url, data=data, follow_redirects=False)


# ----------------------------------------------------------------------------- F6: peran
def test_pilihan_peran_tidak_tersimpan_otomatis(admin, akun):
    uid, _, email = akun()
    page = admin.get(f"/admin/users?q={email}").text
    assert "onchange" not in page and f'form="role-{uid}"' in page and ">Simpan</button>" in page
    assert "diubah" in flash(kirim(admin, f"/admin/users/{uid}/role", role="staf"), "ok")
    assert peran(uid) == "staf"


def test_menjadikan_admin_harus_dikonfirmasi(admin, akun):
    uid, _, email = akun("staf")
    r = kirim(admin, f"/admin/users/{uid}/role", role="admin", next=f"/admin/users?q={email}")
    assert r.status_code == 200 and "Jadikan akun ini Admin?" in r.text and email in r.text
    assert f'href="/admin/users?q={email}"' in r.text  # Batal kembali ke daftar yang sama
    assert peran(uid) == "staf"
    kirim(admin, f"/admin/users/{uid}/role", role="admin", confirm="ya", from_role="staf")
    assert peran(uid) == "admin"
    # mencabut hak Admin juga dikonfirmasi, dan halaman basi ditolak
    assert "Cabut hak Admin" in kirim(admin, f"/admin/users/{uid}/role", role="staf").text
    r = kirim(admin, f"/admin/users/{uid}/role", role="staf", confirm="ya", from_role="dosen")
    assert "berubah sejak halaman dibuka" in r.text and peran(uid) == "admin"
    kirim(admin, f"/admin/users/{uid}/role", role="staf", confirm="ya", from_role="admin")
    assert peran(uid) == "staf"


# ----------------------------------------------------------------------------- F24: hapus akun
def test_hapus_akun_harus_mengetik_nim(admin, akun):
    uid, nim, email = akun()
    r = kirim(admin, f"/admin/users/{uid}/delete")
    assert r.status_code == 200 and email in r.text and nim in r.text and "Nonaktifkan saja" in r.text
    assert kirim(admin, f"/admin/users/{uid}/delete", confirm_text="").status_code == 200 and peran(uid) == "mahasiswa"
    for salah in ("HAPUS", nim + "0"):
        r = kirim(admin, f"/admin/users/{uid}/delete", confirm_text=salah)
        assert "belum cocok" in r.text and peran(uid) == "mahasiswa"
    assert "dihapus" in flash(kirim(admin, f"/admin/users/{uid}/delete", confirm_text=f" {nim} "), "ok")
    assert peran(uid) is None


def test_hapus_massal_menampilkan_nama_dan_minta_jumlah(admin, akun):
    a, b, dosen = akun(name="Budi Pertama"), akun(name="Citra Kedua"), akun("dosen", "Dewi Dosen")
    ids = [a[0], b[0], dosen[0]]
    r = kirim(admin, "/admin/users/bulk-delete", ids=ids)
    assert "Budi Pertama" in r.text and "Citra Kedua" in r.text and "HAPUS 2" in r.text
    assert "1 akun lain dilewati" in r.text and dosen[2] in r.text
    # satu akun berubah peran sebelum tombol ditekan: jumlah tidak cocok, tidak ada yang terhapus
    kirim(admin, f"/admin/users/{b[0]}/role", role="staf")
    r = kirim(admin, "/admin/users/bulk-delete", ids=ids, confirm_text="HAPUS 2")
    assert "belum cocok" in r.text and "HAPUS 1" in r.text and peran(a[0]) == "mahasiswa"
    assert "1 akun mahasiswa dihapus" in flash(
        kirim(admin, "/admin/users/bulk-delete", ids=ids, confirm_text="hapus 1"), "ok")
    assert [peran(i) for i in ids] == [None, "staf", "dosen"]
    assert "Tidak ada akun Mahasiswa" in flash(kirim(admin, "/admin/users/bulk-delete", ids=[dosen[0]]), "err")


def test_nama_akun_di_halaman_konfirmasi_diescape(admin, akun):
    uid, _, _ = akun(name="<b>Nama</b> 'x'")
    r = kirim(admin, f"/admin/users/{uid}/delete")
    assert "<b>Nama</b>" not in r.text and "&lt;b&gt;Nama" in r.text


# ----------------------------------------------------------------------------- F7: standar default
@pytest.fixture()
def profil():
    """Profil baru yang belum default; default semula dipulihkan setelah tes."""
    with db() as s:
        lama = s.query(FormatProfile).filter_by(is_default=True).one().id
        p = FormatProfile(name=f"Profil Konfirmasi {uuid.uuid4().hex[:6]}", program_studi="Manajemen",
                          margin_left_cm=4.0, line_spacing=1.5)
        s.add(p)
        s.commit()
        baru = p.id
    yield lama, baru
    with db() as s:
        s.query(FormatProfile).update({FormatProfile.is_default: False})
        s.get(FormatProfile, lama).is_default = True
        s.delete(s.get(FormatProfile, baru))
        s.commit()


def default_id():
    with db() as s:
        return s.query(FormatProfile).filter_by(is_default=True).one().id


def test_ganti_default_menampilkan_dampak_dan_nilai(admin, profil):
    lama, baru = profil
    url = f"/admin/formats/{baru}/default"
    r = kirim(admin, url)
    assert r.status_code == 200 and default_id() == lama
    assert "3 cm" in r.text and "4 cm" in r.text and "1,5 spasi" in r.text
    assert "Margin kanan" not in r.text  # nilai yang sama tidak ditampilkan
    dampak = re.findall(r"<li>(.+?) \(\d+ akun mahasiswa\)</li>", r.text)
    assert "Sistem Informasi" in dampak and "Manajemen" not in dampak and "Teknik Informatika" not in dampak
    state = re.search(r'name="state" value="(\w+)"', r.text).group(1)

    assert kirim(admin, url, confirm="ya").status_code == 200 and default_id() == lama  # tanpa state
    with db() as s:
        s.get(FormatProfile, baru).margin_left_cm = 3.5
        s.commit()
    r = kirim(admin, url, confirm="ya", state=state)
    assert "berubah sejak halaman dibuka" in r.text and "3,5 cm" in r.text and default_id() == lama

    state = re.search(r'name="state" value="(\w+)"', r.text).group(1)
    assert "menjadi standar default" in flash(kirim(admin, url, confirm="ya", state=state), "ok")
    assert default_id() == baru
    with db() as s:
        log = s.query(AdminAuditLog).filter_by(action="format.jadikan_default").order_by(AdminAuditLog.id.desc()).first()
        assert "Margin kiri: 3 cm -> 3,5 cm" in log.detail


def test_profil_nonaktif_tidak_bisa_dijadikan_default(admin, profil):
    lama, baru = profil
    with db() as s:
        s.get(FormatProfile, baru).is_active = False
        s.commit()
    assert "Aktifkan standar ini" in flash(kirim(admin, f"/admin/formats/{baru}/default"), "err")
    assert default_id() == lama

"""Akun demo: mati secara default, fiktif, dan tidak pernah menjadi Admin (F34)."""
import importlib.util
from pathlib import Path

import pytest
from conftest import ADMIN_EMAIL, login_as, register_user
from test_admin import db

from app import auth
from app.config import Settings, settings
from app.models import User

DEMO = "demo@kwikkiangie.ac.id"


@pytest.fixture(autouse=True)
def pulihkan(client, monkeypatch):
    yield
    monkeypatch.undo()
    auth._login_failures.clear()
    with db() as s:
        auth.seed_demo_user(s)


def seed():
    with db() as s:
        auth.seed_demo_user(s)


def test_bawaan_mati_dan_tanpa_sandi():
    f = Settings.model_fields
    assert f["SEED_DEMO_USER"].default is False and f["DEMO_USER_PASSWORD"].default == ""


def test_halaman_login_memakai_identitas_fiktif(new_client):
    page = new_client().get("/login").text
    assert DEMO in page and "SandiDemo123" in page
    assert "51230144" not in page and "Hans" not in page


@pytest.mark.parametrize("ubah", [{"SEED_DEMO_USER": False}, {"DEMO_USER_PASSWORD": ""}])
def test_dimatikan_menutup_akun_dan_sesinya(new_client, monkeypatch, ubah):
    seed()
    c = new_client()
    with db() as s:
        assert auth.verify_password("SandiDemo123", s.query(User).filter_by(email=DEMO).one().password_hash)
    for k, v in ubah.items():
        monkeypatch.setattr(settings, k, v)
    seed()
    with db() as s:
        assert s.query(User).filter_by(email=DEMO).one().is_active is False
    assert DEMO not in c.get("/login").text
    assert not login_as(c, DEMO, "SandiDemo123").headers.get("HX-Redirect")


def test_akun_demo_tidak_bisa_menjadi_admin(new_client, monkeypatch, capsys):
    monkeypatch.setattr(settings, "ADMIN_EMAIL", DEMO)
    with db() as s:
        auth.seed_admin(s)
        demo = s.query(User).filter_by(email=DEMO).one()
        assert demo.role == "mahasiswa" and "tidak boleh memakai akun demo" in capsys.readouterr().out
        demo.role = "admin"  # misalnya dinaikkan lewat panel
        s.commit()
    assert "SandiDemo123" not in new_client().get("/login").text
    seed()
    with db() as s:
        assert s.query(User).filter_by(email=DEMO).one().role == "mahasiswa"


def test_peringatan_bila_admin_memakai_sandi_demo_lama(monkeypatch, capsys):
    with db() as s:
        auth.seed_admin(s)
        assert "kata sandi demo" not in capsys.readouterr().out
        u = s.query(User).filter_by(email=ADMIN_EMAIL).one()
        asli, u.password_hash = u.password_hash, auth.hash_password("Password123!")
        s.commit()
        auth.seed_admin(s)
        assert "--reset-password" in capsys.readouterr().out
        u.password_hash = asli
        s.commit()


def test_skrip_ganti_sandi(new_client, monkeypatch, capsys):
    path = Path(__file__).parent.parent / "scripts" / "create_admin.py"
    spec = importlib.util.spec_from_file_location("create_admin", path)
    skrip = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(skrip)
    email, c = "uji.gantisandi@kwikkiangie.ac.id", new_client()
    register_user(c, email, "88120001", role="staf")

    def jalankan(*sandi):
        jawab = iter(sandi)
        monkeypatch.setattr(skrip.getpass, "getpass", lambda _: next(jawab))
        monkeypatch.setattr("sys.argv", ["create_admin.py", email, "--reset-password"])
        return skrip.main()

    assert jalankan("SandiBaru456", "Beda12345") == 1
    assert jalankan("pendek", "pendek") == 1
    assert c.get("/dashboard", follow_redirects=False).status_code == 200
    assert jalankan("SandiBaru456", "SandiBaru456") == 0
    assert c.get("/dashboard", follow_redirects=False).status_code == 303  # sesi lama dicabut
    assert not login_as(new_client(), email, "Rahasia123").headers.get("HX-Redirect")
    assert login_as(new_client(), email, "SandiBaru456").headers.get("HX-Redirect")
    assert "SandiBaru456" not in capsys.readouterr().out

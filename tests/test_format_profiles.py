from conftest import make_docx, register_user, login_as
from app.services.doc_checker_service import doc_checker_service as svc
from app.services.format_profile_service import FormatStandard, config_standard

BODY = ["Kalimat uji yang cukup panjang untuk pemeriksaan tata letak dokumen mahasiswa pada pedoman."]


def custom(**kw):
    base = config_standard().__dict__ | kw
    return FormatStandard(**base)


def layout_issues(rep):
    return [i for i in rep["issues"] if i["category"] == "Tata Letak"]


def test_standar_bawaan_tanpa_profil_tidak_berubah():
    assert layout_issues(svc.analyze_docx(make_docx(BODY), "a.docx")) == []


def test_margin_berbeda_valid_bila_profil_jurusan_mengizinkan():
    docx = make_docx(BODY, margins={"left": 4, "right": 3, "top": 3, "bottom": 3})
    assert layout_issues(svc.analyze_docx(docx, "a.docx"))  # gagal di standar bawaan
    std = custom(name="Akuntansi", margin_left_cm=4, margin_right_cm=3, margin_top_cm=3, margin_bottom_cm=3)
    rep = svc.analyze_docx(docx, "a.docx", "skripsi", std)
    assert layout_issues(rep) == [] and rep["profile_name"] == "Akuntansi"


def test_admin_crud_profil_dan_pemakaian_di_checker(admin, new_client):
    r = admin.post("/admin/formats/save", data={
        "name": "Akuntansi Uji", "program_studi": "Akuntansi", "margin_left_cm": 4, "margin_right_cm": 3,
        "margin_top_cm": 3, "margin_bottom_cm": 3, "tolerance_cm": 0.05, "font_size_pt": 12, "line_spacing": 1.5,
        "fonts_skripsi": "Times New Roman", "fonts_magang": "Times New Roman",
    }, follow_redirects=False)
    assert r.status_code == 303 and "ok=" in r.headers["location"]
    assert "Akuntansi Uji" in admin.get("/admin/formats").text
    # nama ganda ditolak
    r = admin.post("/admin/formats/save", data={"name": "Akuntansi Uji", "fonts_skripsi": "A", "fonts_magang": "A"},
                   follow_redirects=False)
    assert r.status_code == 422 and "sudah dipakai standar lain" in r.text
    # validasi rentang
    r = admin.post("/admin/formats/save", data={"name": "Salah", "margin_left_cm": 99, "fonts_skripsi": "A",
                                                "fonts_magang": "A"}, follow_redirects=False)
    assert r.status_code == 422 and "Margin kiri harus berupa angka" in r.text

    mhs = new_client()
    register_user(mhs, "akt.uji@student.kwikkiangie.ac.id", "20240001").text
    c = mhs
    login_as(c, "akt.uji@student.kwikkiangie.ac.id", "Rahasia123")
    page = c.get("/checker").text
    assert "Akuntansi Uji" in page and "IBI KKG - Teknik Informatika (bawaan)" in page

    from app.database import SessionLocal
    from app.models import FormatProfile
    with SessionLocal() as db:
        pid = db.query(FormatProfile).filter_by(name="Akuntansi Uji").one().id
    docx = make_docx(BODY, margins={"left": 4, "right": 3, "top": 3, "bottom": 3})
    r = c.post("/api/checker/analyze", data={"doc_type": "skripsi", "profile_id": pid},
               files={"file": ("a.docx", docx, "x")})
    assert "Akuntansi Uji" in r.text and "Margin Kiri" not in r.text

    # profil default tidak boleh dihapus/dinonaktifkan; profil lain boleh, riwayat tetap ada
    with SessionLocal() as db:
        did = db.query(FormatProfile).filter_by(is_default=True).one().id
    for path in ("delete", "toggle"):
        assert "err=" in admin.post(f"/admin/formats/{did}/{path}", follow_redirects=False).headers["location"]
    assert "ok=" in admin.post(f"/admin/formats/{pid}/delete", follow_redirects=False).headers["location"]
    assert c.get("/checker").status_code == 200


def test_mahasiswa_tidak_bisa_mengakses_admin_formats(new_client):
    c = new_client()
    register_user(c, "mhs.fmt@student.kwikkiangie.ac.id", "20240002")
    login_as(c, "mhs.fmt@student.kwikkiangie.ac.id", "Rahasia123")
    assert c.get("/admin/formats").status_code == 403
    assert c.post("/admin/formats/save", data={"name": "x"}, follow_redirects=False).status_code == 403

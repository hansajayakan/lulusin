import io
import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_tmpdir = tempfile.mkdtemp(prefix="simta_test_")
# Set TEST_DATABASE_URL untuk menjalankan tes pada PostgreSQL (database harus kosong/khusus uji)
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{Path(_tmpdir, 'test.db').as_posix()}"
os.environ["LLM_PROVIDER"] = "local"
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["SECRET_KEY"] = "test-secret-key-0123456789-abcdefghijklmnop"
os.environ["SEED_DEMO_USER"] = "true"
os.environ["DEMO_USER_PASSWORD"] = "SandiDemo123"
os.environ["ADMIN_EMAIL"] = "admin.uji@kwikkiangie.ac.id"
os.environ["ADMIN_PASSWORD"] = "AdminUji12345"
os.environ["GUIDELINE_UPLOAD_DIR"] = str(Path(_tmpdir, "uploads"))

ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as c:
        yield c


def make_docx(paragraphs, landscape=False, margins=None, table_rows=None):
    """paragraphs: list of str atau list of [(teks, italic), ...]"""
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm

    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    m = margins or {"left": 3, "right": 2.5, "top": 2.5, "bottom": 2.5}
    sec.left_margin, sec.right_margin = Cm(m["left"]), Cm(m["right"])
    sec.top_margin, sec.bottom_margin = Cm(m["top"]), Cm(m["bottom"])
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Cm(29.7), Cm(21)
    d.add_paragraph("BAB I PENDAHULUAN")
    for para in paragraphs:
        p = d.add_paragraph()
        segs = [(para, False)] if isinstance(para, str) else para
        for text, italic in segs:
            r = p.add_run(text)
            r.italic = italic
    if table_rows:
        t = d.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for i, row in enumerate(table_rows):
            for j, val in enumerate(row):
                t.cell(i, j).text = val
        if len(table_rows[0]) > 1:
            t.cell(0, 0).merge(t.cell(0, 1))
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def make_pdf(pages):
    """PDF minimal berisi teks per halaman (cukup untuk diekstrak pypdf). pages: list[str]; '' = halaman tanpa teks."""
    def esc(t):
        return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objs = {}
    n_pages = len(pages)
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(n_pages))
    objs[1] = "<< /Type /Catalog /Pages 2 0 R >>"
    objs[2] = f"<< /Type /Pages /Kids [{kids}] /Count {n_pages} >>"
    objs[3] = "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    for i, text in enumerate(pages):
        page_no, content_no = 4 + 2 * i, 5 + 2 * i
        lines = [text[j:j + 80] for j in range(0, len(text), 80)] if text else []
        stream = "BT /F1 11 Tf 40 780 Td 14 TL " + " ".join(f"({esc(l)}) Tj T*" for l in lines) + " ET" if lines else ""
        objs[page_no] = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {content_no} 0 R "
                         f"/Resources << /Font << /F1 3 0 R >> >> >>")
        objs[content_no] = f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream"
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for num in sorted(objs):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n{objs[num]}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for num in sorted(objs):
        out += f"{offsets[num]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


@pytest.fixture()
def new_client(client):
    """Pabrik klien HTTP terpisah (cookie sendiri) pada aplikasi yang sama; lifespan sudah dijalankan oleh fixture `client`."""
    from fastapi.testclient import TestClient
    from app.main import app

    def _make():
        return TestClient(app)

    return _make


def register_user(c, email, nim, role="mahasiswa", password="Rahasia123", name="Pengguna Uji"):
    return c.post("/api/auth/register", data={
        "full_name": name, "nim": nim, "program_studi": "Teknik Informatika", "role": role,
        "email": email, "password": password,
    }, headers={"HX-Request": "true"})


def login_as(c, email, password):
    return c.post("/api/auth/login", data={"email": email, "password": password}, headers={"HX-Request": "true"})


@pytest.fixture()
def admin(new_client):
    c = new_client()
    r = login_as(c, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert r.headers.get("HX-Redirect") == "/dashboard", r.text
    return c

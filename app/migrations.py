"""
Migrasi skema ringan yang dijalankan otomatis saat server start (idempoten).

`Base.metadata.create_all()` hanya membuat tabel BARU; ia tidak menambah kolom ke tabel lama.
Modul ini menambah kolom yang dibutuhkan versi baru ke tabel yang sudah ada, sehingga database
Docker lama (beserta datanya) tetap dipakai tanpa perlu dihapus. Berkas SQL yang setara tersedia di
database/migrations/002_admin_dan_pedoman.sql untuk dijalankan manual bila diinginkan.
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def _columns(engine: Engine, table: str) -> set[str]:
    insp = inspect(engine)
    if table not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def ensure_schema(engine: Engine) -> list[str]:
    """Mengembalikan daftar perubahan yang diterapkan (kosong jika skema sudah mutakhir)."""
    applied: list[str] = []
    is_pg = engine.dialect.name == "postgresql"
    true_lit = "TRUE" if is_pg else "1"

    kc_cols = _columns(engine, "knowledge_chunks")
    with engine.begin() as conn:
        if kc_cols and "guideline_id" not in kc_cols:
            conn.execute(text(
                "ALTER TABLE knowledge_chunks ADD COLUMN guideline_id INTEGER "
                "REFERENCES guideline_documents(id) ON DELETE CASCADE"
            ))
            conn.execute(text(
                "CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_guideline ON knowledge_chunks(guideline_id)"
            ))
            applied.append("knowledge_chunks.guideline_id")
        if kc_cols and "is_active" not in kc_cols:
            conn.execute(text(
                f"ALTER TABLE knowledge_chunks ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT {true_lit}"
            ))
            applied.append("knowledge_chunks.is_active")
    dc_cols = _columns(engine, "document_checks")
    with engine.begin() as conn:
        if dc_cols and "profile_id" not in dc_cols:
            # format_profiles dibuat oleh create_all() sebelum fungsi ini dipanggil
            conn.execute(text(
                "ALTER TABLE document_checks ADD COLUMN profile_id INTEGER "
                "REFERENCES format_profiles(id) ON DELETE SET NULL"
            ))
            applied.append("document_checks.profile_id")
        if dc_cols and "profile_name" not in dc_cols:
            conn.execute(text("ALTER TABLE document_checks ADD COLUMN profile_name VARCHAR(120)"))
            applied.append("document_checks.profile_name")
    return applied

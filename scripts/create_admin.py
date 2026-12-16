"""
Membuat atau menjadikan sebuah akun sebagai Admin Lulusin.

Contoh (dari folder proyek):
    python scripts/create_admin.py 51230144@kwikkiangie.ac.id            # akun sudah terdaftar -> dijadikan Admin
    python scripts/create_admin.py admin@kwikkiangie.ac.id --password "KataSandiKuat123"   # akun baru

Di Docker:
    docker compose exec web python scripts/create_admin.py 51230144@kwikkiangie.ac.id
"""
import argparse
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth import hash_password  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.migrations import ensure_schema  # noqa: E402
from app.models import User  # noqa: E402
from app.schemas import PROGRAM_STUDI_OPTIONS, RegisterSchema, validate_campus_email  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("email")
    ap.add_argument("--password", help="Wajib bila akun belum terdaftar (min. 8 karakter, huruf + angka)")
    ap.add_argument("--name", default="Administrator Lulusin")
    args = ap.parse_args()

    try:
        email = validate_campus_email(args.email)
    except ValueError as exc:
        print(f"Email tidak valid: {exc}")
        return 1

    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if user:
            user.role, user.is_active = "admin", True
            db.commit()
            print(f"OK: {email} sekarang Admin.")
            return 0
        if not args.password:
            print("Akun belum terdaftar. Tambahkan --password untuk membuat akun Admin baru.")
            return 1
        try:
            RegisterSchema(full_name=args.name, nim="ADMIN12345", program_studi=PROGRAM_STUDI_OPTIONS[0],
                           email=email, password=args.password)
        except ValueError as exc:
            print(f"Kata sandi tidak memenuhi syarat: {exc}")
            return 1
        db.add(User(email=email, full_name=args.name, nim="ADMIN-" + secrets.token_hex(3).upper(),
                    program_studi=PROGRAM_STUDI_OPTIONS[0], role="admin",
                    password_hash=hash_password(args.password), is_active=True,
                    created_at=datetime.now(timezone.utc)))
        db.commit()
        print(f"OK: akun Admin {email} dibuat.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())

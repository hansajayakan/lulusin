"""
Membuat atau menjadikan sebuah akun sebagai Admin Lulusin.

Contoh (dari folder proyek):
    python scripts/create_admin.py nama@kwikkiangie.ac.id                # akun sudah terdaftar -> dijadikan Admin
    python scripts/create_admin.py admin@kwikkiangie.ac.id --password "KataSandiKuat123"   # akun baru
    python scripts/create_admin.py admin@kwikkiangie.ac.id --reset-password              # ganti kata sandi (diketik, tidak tampil)

Di Docker:
    docker compose exec web python scripts/create_admin.py nama@kwikkiangie.ac.id
    docker compose exec web python scripts/create_admin.py nama@kwikkiangie.ac.id --reset-password
"""
import argparse
import getpass
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.auth import demo_email, hash_password, revoke_user_sessions  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.migrations import ensure_schema  # noqa: E402
from app.models import User  # noqa: E402
from app.schemas import PROGRAM_STUDI_OPTIONS, RegisterSchema, validate_campus_email  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("email")
    ap.add_argument("--password", help="Wajib bila akun belum terdaftar (min. 8 karakter, huruf + angka)")
    ap.add_argument("--name", default="Administrator Lulusin")
    ap.add_argument("--reset-password", action="store_true", help="Ganti kata sandi akun yang sudah terdaftar")
    args = ap.parse_args()

    try:
        email = validate_campus_email(args.email)
    except ValueError as exc:
        print(f"Email tidak valid: {exc}")
        return 1

    if email == demo_email():
        print("Akun demo tidak boleh dijadikan Admin karena kata sandinya tampil di halaman login.")
        return 1

    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if args.reset_password:
            if not user:
                print("Akun belum terdaftar.")
                return 1
            new = getpass.getpass("Kata sandi baru: ")
            if new != getpass.getpass("Ulangi kata sandi baru: "):
                print("Kedua kata sandi tidak sama. Tidak ada yang diubah.")
                return 1
            try:
                RegisterSchema(full_name=args.name, nim="ADMIN12345", program_studi=PROGRAM_STUDI_OPTIONS[0],
                               email=email, password=new)
            except ValueError as exc:
                print(f"Kata sandi tidak memenuhi syarat: {exc.errors()[0]['msg']}")
                return 1
            user.password_hash = hash_password(new)
        if user:
            user.role, user.is_active = "admin", True
            db.commit()
            if args.reset_password:
                n = revoke_user_sessions(db, user.id, "ganti_sandi")
                print(f"OK: kata sandi diganti dan {n} sesi login lama dicabut.")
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

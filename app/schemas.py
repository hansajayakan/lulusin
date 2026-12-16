import re
from pydantic import BaseModel, Field, field_validator
from app.config import settings


EMAIL_PATTERN = re.compile(
    r"^[a-z0-9._%+-]+@([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$"
)


def allowed_email_domains() -> list[str]:
    """Domain induk yang diizinkan (dapat lebih dari satu, pisahkan dengan koma di .env)."""
    return [
        d.strip().lower().lstrip("@").lstrip(".")
        for d in settings.ALLOWED_EMAIL_DOMAIN.split(",")
        if d.strip()
    ]


def allowed_domain_label() -> str:
    """Label ramah pengguna, mis. '@kwikkiangie.ac.id (termasuk subdomain seperti @student.kwikkiangie.ac.id)'."""
    domains = allowed_email_domains()
    primary = domains[0] if domains else "kwikkiangie.ac.id"
    return f"@{primary} atau subdomainnya (mis. @student.{primary})"


def is_campus_email(email: str) -> bool:
    """
    True jika domain email SAMA DENGAN domain kampus atau merupakan SUBDOMAIN-nya.
    Contoh valid  : nim@kwikkiangie.ac.id, nim@student.kwikkiangie.ac.id
    Contoh ditolak: nim@gmail.com, nim@fakekwikkiangie.ac.id, nim@kwikkiangie.ac.id.evil.com
    """
    email = (email or "").strip().lower()
    if email.count("@") != 1:
        return False
    domain = email.rsplit("@", 1)[1]
    for allowed in allowed_email_domains():
        if domain == allowed or domain.endswith("." + allowed):
            return True
    return False


def validate_campus_email(value: str) -> str:
    email = (value or "").strip().lower()
    if len(email) > 150 or not EMAIL_PATTERN.match(email):
        raise ValueError("Format alamat email tidak valid.")
    if not is_campus_email(email):
        raise ValueError(
            "Akses ditolak! Hanya email resmi kampus "
            f"{allowed_domain_label()} yang diizinkan masuk ke sistem ini."
        )
    return email


PROGRAM_STUDI_OPTIONS = [
    "Teknik Informatika",
    "Sistem Informasi",
    "Akuntansi",
    "Manajemen",
    "Administrasi Bisnis",
    "Ilmu Komunikasi",
]

class RegisterSchema(BaseModel):
    full_name: str = Field(..., min_length=3, max_length=120)
    nim: str = Field(..., min_length=5, max_length=20)
    program_studi: str = Field(default="Teknik Informatika", max_length=80)
    role: str = Field(default="mahasiswa", max_length=20)
    email: str
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("role")
    @classmethod
    def check_role(cls, v: str) -> str:
        v = (v or "mahasiswa").strip().lower()
        if v not in ("mahasiswa", "dosen", "staf"):  # 'admin' hanya bisa diberikan oleh Admin
            raise ValueError("Peran tidak valid. Pilih Mahasiswa, Dosen, atau Staf.")
        return v

    @field_validator("full_name")
    @classmethod
    def check_full_name(cls, v: str) -> str:
        cleaned = re.sub(r"\s+", " ", v).strip()
        if len(cleaned) < 3:
            raise ValueError("Nama lengkap minimal 3 karakter.")
        return cleaned

    @field_validator("program_studi")
    @classmethod
    def check_program_studi(cls, v: str) -> str:
        cleaned = v.strip()
        if cleaned not in PROGRAM_STUDI_OPTIONS:
            raise ValueError("Program studi tidak dikenali. Pilih dari daftar yang tersedia.")
        return cleaned

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        if not (re.search(r"[A-Za-z]", v) and re.search(r"\d", v)):
            raise ValueError("Kata sandi minimal 8 karakter dan wajib mengandung huruf serta angka.")
        return v

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_campus_email(v)

    @field_validator("nim")
    @classmethod
    def check_nim(cls, v: str) -> str:
        cleaned = v.strip()
        if not re.match(r"^[A-Za-z0-9-]+$", cleaned):
            raise ValueError("NIM/NIDN/NIP hanya boleh berisi huruf, angka, atau tanda hubung (-).")
        return cleaned


class LoginSchema(BaseModel):
    email: str
    password: str = Field(..., min_length=1)

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        return validate_campus_email(v)


class ChatQuerySchema(BaseModel):
    session_id: int | None = None
    message: str = Field(..., min_length=2, max_length=2000)
    topic_scope: str = Field(default="all")  # 'all', 'magang', 'skripsi'

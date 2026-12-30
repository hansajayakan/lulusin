"""Profil standar format per program studi untuk Document Quality Checker."""
import hashlib
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.models import FormatProfile, User
from app.schemas import PROGRAM_STUDI_OPTIONS

DEFAULT_PROFILE_NAME = "IBI KKG - Teknik Informatika (bawaan)"


class ProfileError(ValueError):
    """Kesalahan validasi profil. `errors` berisi {nama isian: pesan} dan aman ditampilkan ke Admin."""

    def __init__(self, errors: Dict[str, str]):
        super().__init__(" ".join(errors.values()))
        self.errors = errors


# nama isian -> (label, minimum, maksimum, satuan, nilai awal); dipakai formulir dan validasi server
NUMBER_FIELDS = {
    "margin_left_cm": ("Margin kiri", 0.5, 8, "cm", 3.0),
    "margin_right_cm": ("Margin kanan", 0.5, 8, "cm", 2.5),
    "margin_top_cm": ("Margin atas", 0.5, 8, "cm", 2.5),
    "margin_bottom_cm": ("Margin bawah", 0.5, 8, "cm", 2.5),
    "tolerance_cm": ("Toleransi", 0, 0.5, "cm", 0.05),
    "font_size_pt": ("Ukuran font", 8, 16, "pt", 12.0),
    "line_spacing": ("Spasi baris", 1, 3, "", 2.0),
}


@dataclass(frozen=True)
class FormatStandard:
    """Nilai standar yang dipakai pemeriksa; terlepas dari ORM agar mudah diuji."""
    name: str
    margin_left_cm: float
    margin_right_cm: float
    margin_top_cm: float
    margin_bottom_cm: float
    tolerance_cm: float
    font_size_pt: float
    line_spacing: float
    fonts_skripsi: Tuple[str, ...]
    fonts_magang: Tuple[str, ...]

    def fonts_for(self, doc_type: str) -> Tuple[str, ...]:
        return self.fonts_magang if doc_type == "magang" else self.fonts_skripsi


def _split_fonts(raw: str) -> Tuple[str, ...]:
    return tuple(f.strip() for f in (raw or "").split(",") if f.strip())


def config_standard() -> FormatStandard:
    """Standar bawaan dari app/config.py (dipakai bila tidak ada profil di database)."""
    return FormatStandard(
        name=DEFAULT_PROFILE_NAME,
        margin_left_cm=settings.MARGIN_LEFT_CM,
        margin_right_cm=settings.MARGIN_RIGHT_CM,
        margin_top_cm=settings.MARGIN_TOP_CM,
        margin_bottom_cm=settings.MARGIN_BOTTOM_CM,
        tolerance_cm=settings.TOLERANCE_CM,
        font_size_pt=settings.STANDARD_FONT_SIZE_PT,
        line_spacing=settings.STANDARD_LINE_SPACING,
        fonts_skripsi=("Times New Roman", "Roman", "Arial"),
        fonts_magang=("Times New Roman",),
    )


def to_standard(p: FormatProfile) -> FormatStandard:
    return FormatStandard(
        name=p.name,
        margin_left_cm=p.margin_left_cm, margin_right_cm=p.margin_right_cm,
        margin_top_cm=p.margin_top_cm, margin_bottom_cm=p.margin_bottom_cm,
        tolerance_cm=p.tolerance_cm, font_size_pt=p.font_size_pt, line_spacing=p.line_spacing,
        fonts_skripsi=_split_fonts(p.fonts_skripsi) or ("Times New Roman",),
        fonts_magang=_split_fonts(p.fonts_magang) or ("Times New Roman",),
    )


def bootstrap_default_profile(db: Session) -> None:
    """Membuat profil bawaan (dari config) bila tabel kosong, sehingga perilaku lama tidak berubah."""
    if db.query(FormatProfile).count():
        return
    c = config_standard()
    db.add(FormatProfile(
        name=c.name, program_studi="Teknik Informatika",
        description="Standar bawaan sistem: Pedoman Skripsi/Magang IBI Kwik Kian Gie.",
        margin_left_cm=c.margin_left_cm, margin_right_cm=c.margin_right_cm,
        margin_top_cm=c.margin_top_cm, margin_bottom_cm=c.margin_bottom_cm,
        tolerance_cm=c.tolerance_cm, font_size_pt=c.font_size_pt, line_spacing=c.line_spacing,
        fonts_skripsi=", ".join(c.fonts_skripsi), fonts_magang=", ".join(c.fonts_magang),
        is_default=True, is_active=True,
    ))
    db.commit()


def active_profiles(db: Session) -> List[FormatProfile]:
    return (
        db.query(FormatProfile).filter(FormatProfile.is_active.is_(True))
        .order_by(FormatProfile.is_default.desc(), FormatProfile.name).all()
    )


def default_profile(db: Session) -> Optional[FormatProfile]:
    return (
        db.query(FormatProfile)
        .filter(FormatProfile.is_default.is_(True), FormatProfile.is_active.is_(True)).first()
        or db.query(FormatProfile).filter(FormatProfile.is_active.is_(True)).order_by(FormatProfile.id).first()
    )


def profile_for_prodi(db: Session, program_studi: str) -> Optional[FormatProfile]:
    """Profil aktif untuk prodi tertentu; jika tidak ada, kembali ke profil default."""
    key = (program_studi or "").strip().lower()
    for p in active_profiles(db):
        if p.program_studi and p.program_studi.strip().lower() == key:
            return p
    return default_profile(db)


def default_change(db: Session, new: FormatProfile) -> dict:
    """
    Dampak menjadikan `new` standar default: nilai lama ke baru, serta prodi yang memakai default karena
    tidak punya profil aktif sendiri. `state` berubah bila salah satu profil diubah setelah halaman dibuka.
    """
    old = default_profile(db)
    own = {p.program_studi.strip().lower() for p in active_profiles(db) if (p.program_studi or "").strip()}
    counts = dict(
        db.query(User.program_studi, func.count(User.id))
        .filter(User.role == "mahasiswa").group_by(User.program_studi).all()
    )
    names = list(PROGRAM_STUDI_OPTIONS) + sorted(p for p in counts if p not in PROGRAM_STUDI_OPTIONS)
    affected = [(p, counts.get(p, 0)) for p in names if p.strip().lower() not in own]

    def num(unit: str):
        return lambda v: f"{v:g}".replace(".", ",") + unit

    fields = (
        ("Margin kiri", "margin_left_cm", num(" cm")), ("Margin kanan", "margin_right_cm", num(" cm")),
        ("Margin atas", "margin_top_cm", num(" cm")), ("Margin bawah", "margin_bottom_cm", num(" cm")),
        ("Toleransi margin", "tolerance_cm", num(" cm")), ("Ukuran font", "font_size_pt", num(" pt")),
        ("Spasi baris", "line_spacing", num(" spasi")),
        ("Font skripsi", "fonts_skripsi", str), ("Font magang", "fonts_magang", str),
    )
    rows = []
    for label, attr, fmt in fields:
        before, after = (fmt(getattr(old, attr)) if old else "-"), fmt(getattr(new, attr))
        rows.append({"label": label, "old": before, "new": after, "changed": before != after})
    raw_state = repr([(old.id if old else None), new.id, rows, affected])
    return {"old": old, "new": new, "rows": rows, "affected": affected,
            "state": hashlib.sha256(raw_state.encode()).hexdigest()[:16]}


def prodi_notice(db: Session, profile: Optional[FormatProfile], program_studi: str) -> Optional[str]:
    """
    Peringatan bila standar yang dipakai disusun untuk prodi lain. None bila cocok, atau bila
    profilnya memang berlaku untuk semua prodi (program_studi kosong).
    """
    prodi = (program_studi or "").strip()
    if profile is None or not (profile.program_studi or "").strip():
        return None
    if profile.program_studi.strip().lower() == prodi.lower():
        return None
    own = next((p for p in active_profiles(db)
                if p.program_studi and p.program_studi.strip().lower() == prodi.lower()), None)
    if own:
        return (f"Standar ini disusun untuk {profile.program_studi}, sedangkan program studi Anda {prodi}. "
                f"Standar untuk program studi Anda: {own.name}.")
    return (f"Belum ada standar format khusus untuk {prodi}. Standar yang dipakai disusun untuk "
            f"{profile.program_studi}, jadi hasilnya bisa berbeda dari ketentuan program studi Anda. "
            "Pastikan ketentuannya kepada dosen pembimbing sebelum mencetak.")


def resolve_profile(db: Session, profile_id: Optional[int], program_studi: str) -> Optional[FormatProfile]:
    if profile_id:
        p = db.get(FormatProfile, profile_id)
        if p and p.is_active:
            return p
    return profile_for_prodi(db, program_studi)


def form_values(profile: Optional[FormatProfile] = None) -> Dict[str, str]:
    """Isi awal formulir: nilai profil yang diubah, atau nilai bawaan untuk profil baru."""
    if profile is None:
        std = config_standard()
        return {
            "name": "", "program_studi": "", "description": "",
            **{field: f"{spec[4]:g}" for field, spec in NUMBER_FIELDS.items()},
            "fonts_skripsi": ", ".join(std.fonts_skripsi), "fonts_magang": ", ".join(std.fonts_magang),
        }
    return {
        "name": profile.name, "program_studi": profile.program_studi or "", "description": profile.description or "",
        **{field: f"{getattr(profile, field):g}" for field in NUMBER_FIELDS},
        "fonts_skripsi": profile.fonts_skripsi, "fonts_magang": profile.fonts_magang,
    }


def validate_and_clean(form: Dict[str, str]) -> dict:
    """Memeriksa seluruh isian sekaligus; melempar ProfileError berisi semua kesalahan per isian."""
    errors: Dict[str, str] = {}
    vals: dict = {}

    vals["name"] = form["name"].strip()
    if not (3 <= len(vals["name"]) <= 120):
        errors["name"] = "Nama standar harus 3 sampai 120 karakter."

    vals["program_studi"] = form["program_studi"].strip() or None
    if vals["program_studi"] and vals["program_studi"] not in PROGRAM_STUDI_OPTIONS:
        errors["program_studi"] = "Program studi tidak dikenali. Pilih dari daftar."

    vals["description"] = form["description"].strip() or None
    if len(vals["description"] or "") > 1000:
        errors["description"] = "Keterangan maksimal 1000 karakter."

    for field, (label, low, high, unit, _) in NUMBER_FIELDS.items():
        try:
            value = float(form[field].strip().replace(",", "."))
        except ValueError:
            value = float("nan")
        if low <= value <= high:  # NaN selalu gagal
            vals[field] = value
        else:
            span = f"{low:g} sampai {high:g} {unit}".replace(".", ",").strip()
            errors[field] = f"{label} harus berupa angka {span}."

    for field, label in (("fonts_skripsi", "skripsi"), ("fonts_magang", "magang")):
        vals[field] = ", ".join(_split_fonts(form[field]))
        if not vals[field]:
            errors[field] = f"Isi minimal satu font untuk {label}."
        elif len(vals[field]) > 200:
            errors[field] = f"Daftar font untuk {label} maksimal 200 karakter."

    if errors:
        raise ProfileError(errors)
    return vals


def name_taken(db: Session, name: str, exclude_id: Optional[int] = None) -> bool:
    q = db.query(FormatProfile).filter(FormatProfile.name == name)
    if exclude_id:
        q = q.filter(FormatProfile.id != exclude_id)
    return q.first() is not None


def set_default(db: Session, p: FormatProfile) -> None:
    db.query(FormatProfile).filter(FormatProfile.id != p.id).update({FormatProfile.is_default: False})
    p.is_default = True
    p.is_active = True
    db.commit()

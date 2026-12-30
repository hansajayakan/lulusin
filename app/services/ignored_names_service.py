"""
Nama yang ditandai mahasiswa dengan tombol "Ini nama, abaikan".

Daftarnya disimpan di summary_json hasil pemeriksaan (kunci "ignored"). Temuannya sendiri tidak dihapus,
hanya tidak ditampilkan dan tidak dihitung, sehingga selalu bisa dibatalkan.
"""
import json
import re
from typing import Iterable, List, Optional

from app.models import DocumentCheck
from app.services.doc_checker_service import score_breakdown

CATEGORY = "Istilah Asing"
MAX_NAMES = 300  # daftar ikut terbawa ke setiap pemeriksaan berikutnya, jadi tidak boleh tumbuh tanpa batas


def term_of(category: str, found_value: str) -> Optional[str]:
    """"'Happy Garden' (belum dicetak miring)" -> "Happy Garden". None bila bukan temuan istilah asing."""
    term = re.match(r"'(.+?)' \(", found_value) if category == CATEGORY else None
    return term[1] if term else None


def covers(name: str, term: str) -> bool:
    """
    Nama berhuruf kapital ("Ozone", juga "OZONE") tidak ikut menyembunyikan kata biasa "ozone",
    karena kata itu masih mungkin istilah asing yang perlu dicetak miring.
    """
    return name.lower() == term.lower() and (term != term.lower() or name == name.lower())


def ignored_names(row: Optional[DocumentCheck]) -> List[str]:
    return json.loads(row.summary_json).get("ignored", []) if row and row.summary_json else []


def is_ignored(names: Iterable[str], category: str, found_value: str) -> bool:
    term = term_of(category, found_value)
    return term is not None and any(covers(name, term) for name in names)


def add_name(names: List[str], name: str) -> List[str]:
    return ([n for n in names if not covers(name, n)] + [name])[-MAX_NAMES:]


def save_names(row: DocumentCheck, names: List[str]) -> None:
    """Menyimpan daftar dan menghitung ulang jumlah serta skor, supaya riwayat dan dashboard ikut sama."""
    summary = json.loads(row.summary_json) if row.summary_json else {}
    row.summary_json = json.dumps({**summary, "ignored": names}, ensure_ascii=False)
    left = sum(1 for i in row.issues if i.category == CATEGORY and not is_ignored(names, i.category, i.found_value))
    row.total_issues += left - row.italic_issues
    row.italic_issues = left
    row.compliance_score = round(sum(part["points"] for part in score_breakdown({
        "layout_issues": row.layout_issues, "font_spacing_issues": row.font_spacing_issues,
        "typo_issues": row.typo_issues, "italic_issues": left,
    })), 1)

"""
Menyiapkan laporan checker untuk ditampilkan: gambar halaman berskala dan catatan revisi.

Hanya mengolah hasil yang sudah tersimpan. Tidak ada penilaian baru di sini, sehingga tampilan
tidak bisa berbeda dengan CSV maupun skor.
"""
import re
from typing import Any, Dict, List, Optional

A4 = (21.0, 29.7)
SIDES = (("left", "kiri"), ("right", "kanan"), ("top", "atas"), ("bottom", "bawah"))
CATEGORIES = (
    ("Tata Letak", "Tata letak"),
    ("Font & Spasi", "Font dan spasi"),
    ("Typo KBBI", "Ejaan KBBI"),
    ("Istilah Asing", "Istilah asing"),
)
MAX_FRAGMENTS = 80  # dokumen dengan ratusan temuan tidak membuat halaman HTML membengkak
MIN_OVERLAP = 12    # huruf yang harus sama persis sebelum dua kutipan disambung


def _numbers(text: str) -> str:
    """'4.0 cm' -> '4 cm', '21.59' -> '21,59'."""
    return re.sub(r"(\d+)\.(\d+)", lambda m: f"{m[1]},{m[2].rstrip('0')}".rstrip(","), text)


def correction(item: Dict[str, Any]) -> Dict[str, Any]:
    """Memecah satu temuan menjadi label, yang salah, dan yang benar. Pola tak dikenal tampil apa adanya."""
    found, expected = item["found_value"], item["expected_standard"]
    out = {"label": "", "wrong": _numbers(found), "right": _numbers(expected), "italic": False, "unsure": False, "how": ""}
    category = item["category"]
    if category == "Tata Letak":
        side = re.search(r"\((Margin \w+)\)$", item["location"])
        out["label"] = side[1].capitalize() if side else "Kertas"
        if side:
            # Halaman lanskap menerima dua nilai: "3.0/2.5 cm"
            out["right"] = _numbers(re.sub(r"\s*\([^)]*\)$", "", expected)).replace("/", " atau ")
        elif expected.startswith("A4"):
            out["wrong"], out["right"] = _numbers(found).replace(" cm × ", " × "), "A4"
        out["how"] = _numbers(item["suggestion"])
    elif category == "Font & Spasi":
        label, _, value = found.partition(": ")
        if value:
            out["label"], out["wrong"] = label, _numbers(value)
        out["right"] = _numbers(re.sub(r"\s*\(isi utama\)$", "", expected))
        if label == "Jenis font":
            fonts = expected.split(" / ")
            out["right"] = fonts[0] if len(fonts) == 1 else f"{', '.join(fonts[:-1])} atau {fonts[-1]}"
        if label == "Spasi baris":  # jenis dan ukuran font sudah jelas dari koreksinya
            out["how"] = _numbers(item["suggestion"])
    elif category == "Typo KBBI":
        wrong, right = re.match(r"'(.+?)'(?: \(|$)", found), re.search(r"'(.+)'", expected)
        if wrong and right:
            out["wrong"], out["right"] = wrong[1], right[1]
            out["unsure"] = expected.startswith("Kemungkinan")
        else:
            out["how"] = item["suggestion"]
    elif category == "Istilah Asing":
        term = re.match(r"'(.+?)' \(", found)
        if term:
            out["wrong"], out["right"], out["italic"] = term[1], term[1], True
        else:
            out["how"] = item["suggestion"]
    return out


def _paper_size(section: Dict[str, Any]) -> Optional[tuple]:
    size = re.match(r"([\d.]+) x ([\d.]+) cm", section.get("paper") or "")
    if not size:
        return None
    width, height = float(size[1]), float(size[2])
    return (width, height) if width > 0 and height > 0 else None


def _wrong_margins(section: Dict[str, Any], row_of: Dict[str, int]) -> tuple:
    """Margin untuk digambar (cm), dan margin yang salah beserta letak standarnya."""
    width, height = _paper_size(section)
    margins, wrong = {}, []
    for side, label in SIDES:
        limit = (width if side in ("left", "right") else height) * 0.45
        actual = section[f"{side}_cm"]
        margins[side] = min(max(actual, 0), limit)
        if section[f"{side}_ok"]:
            continue
        options = (section.get("std") or {}).get(side)
        # Di halaman lanskap nilai ini bisa salah karena pasangannya: jangan menyarankan angka yang sama
        others = [v for v in options or [] if abs(v - actual) > 0.05] or options
        std = min(others, key=lambda v: abs(v - actual)) if others else None
        drawn = min(max(std, 0), limit) if std is not None else margins[side]
        wrong.append({
            "side": side, "label": label, "actual": actual, "std": std, "std_at": drawn, "at": margins[side],
            "from": min(drawn, margins[side]), "size": abs(drawn - margins[side]),
            "n": row_of.get(f"Section {section['section']} (Margin {label.capitalize()})"),
        })
    return margins, wrong


def _layout_rows(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    return {r["location"]: r["n"] for r in rows if r["category"] == "Tata Letak"}


def page_figure(sections: List[Dict[str, Any]], rows: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Ukuran (cm) untuk menggambar section bermasalah yang pertama, atau section pertama bila semuanya benar."""
    usable = [s for s in sections if _paper_size(s)]
    if not usable:
        return None
    keys = ["paper_ok"] + [f"{side}_ok" for side, _ in SIDES]
    section = next((s for s in usable if not all(s.get(k, True) for k in keys)), usable[0])
    width, height = _paper_size(section)
    landscape = section.get("landscape", width > height)
    a4 = A4[::-1] if landscape else A4
    row_of = _layout_rows(rows)
    margins, wrong = _wrong_margins(section, row_of)
    paper_ok = section.get("paper_ok", True)
    return {
        "section": section["section"], "total": len(sections), "width": width, "height": height,
        "margins": margins, "wrong": wrong, "paper_ok": paper_ok, "a4": a4, "paper_n": row_of.get(f"Section {section['section']}"),
        "box": (width, height) if paper_ok else (max(width, a4[0]), max(height, a4[1])),
    }


def manuscript_marks(
    rows: List[Dict[str, Any]], sections: List[Dict[str, Any]], file: Optional[Dict[str, int]],
) -> Optional[Dict[str, Any]]:
    """
    Petunjuk bagi browser untuk menandai naskah lengkap: paragraf mana, kata apa, dan margin section mana.
    Isi naskahnya tidak ikut, karena berkas mahasiswa tidak disimpan. None untuk hasil versi lama.
    """
    if not file:
        return None
    marks = []
    for row in rows:
        word = re.match(r"'(.+?)'(?: \(|$)", row["found_value"])
        for anchor in row["anchors"]:
            if anchor is not None:
                marks.append({"n": row["n"], "p": anchor, "word": word[1] if word else "",
                              "italic": row["category"] == "Istilah Asing"})
    row_of = _layout_rows(rows)
    layout = []
    for section in sections:
        landscape = section.get("landscape", False)
        layout.append({
            "wrong": _wrong_margins(section, row_of)[1] if _paper_size(section) else [],
            "paper_n": None if section.get("paper_ok", True) else row_of.get(f"Section {section['section']}"),
            "a4": A4[::-1] if landscape else A4,
        })
    return {"file": file, "marks": marks, "sections": layout}


def standard_figure(margins: Dict[str, float]) -> Dict[str, Any]:
    """Halaman A4 kosong dengan margin standar, untuk ditunjukkan sebelum ada dokumen."""
    return {"width": A4[0], "height": A4[1], "margins": margins, "wrong": [], "paper_ok": True, "a4": A4, "box": A4}


def _join(a: Dict[str, Any], b: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Menyambung dua kutipan dari paragraf yang sama bila ujungnya bertumpuk."""
    ta, tb = a["text"], b["text"]
    shift = ta.find(tb)
    if shift >= 0:
        return {**a, "marks": a["marks"] + [(s + shift, e + shift, n) for s, e, n in b["marks"]]}
    if tb in ta or ta in tb:
        return _join(b, a)
    for size in range(min(len(ta), len(tb)), MIN_OVERLAP - 1, -1):
        if ta.endswith(tb[:size]):
            shift = len(ta) - size
            return {"text": ta + tb[size:], "cut_start": a["cut_start"], "cut_end": b["cut_end"],
                    "marks": a["marks"] + [(s + shift, e + shift, n) for s, e, n in b["marks"]]}
    return None


def _segments(fragment: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Teks dipecah di tiap kata yang ditandai, agar templat tidak perlu menyusun HTML sendiri."""
    out, at, text = [], 0, fragment["text"]
    for start, end, n in sorted(fragment["marks"]):
        if start < at:
            continue
        out += [{"text": text[at:start], "n": None}, {"text": text[start:end], "n": n}]
        at = end
    return [s for s in out + [{"text": text[at:], "n": None}] if s["text"]]


def page_excerpts(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Kutipan temuan per paragraf. Kutipan yang bertumpuk disambung supaya paragrafnya terbaca utuh."""
    paragraphs: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        for place in row["places"]:
            raw = f"{place['before']}{place['hit']}{place['after']}"
            if not raw.strip():
                continue
            if place["location"] not in paragraphs and len(paragraphs) >= MAX_FRAGMENTS:
                continue
            para = paragraphs.setdefault(place["location"], {"whole": [], "parts": []})
            lead = 1 if raw.startswith("…") else 0
            body = raw[lead:].removesuffix("…")
            start = len(place["before"]) - lead
            part = {"text": body, "cut_start": bool(lead), "cut_end": raw.endswith("…"),
                    "marks": [(start, start + len(place["hit"]), row["n"])] if place["hit"] else []}
            if not place["hit"]:
                para["whole"].append(row["n"])
            for i, other in enumerate(para["parts"]):
                joined = _join(other, part) or _join(part, other)
                if joined:
                    para["parts"][i] = joined
                    break
            else:
                para["parts"].append(part)

    out, last_head = [], None
    for location, para in paragraphs.items():
        head = " › ".join(location.split(" › ")[:-1])
        out.append({
            "head": head if head != last_head else "",
            "rows": " ".join(str(n) for n in para["whole"]),
            "parts": [{"cut_start": p["cut_start"], "cut_end": p["cut_end"], "segments": _segments(p)} for p in para["parts"]],
        })
        last_head = head
    return out


def revision_view(rows: List[Dict[str, Any]], sections: List[Dict[str, Any]], counts: Dict[str, int]) -> Dict[str, Any]:
    """Baris bertanda "ignored" hanya tampil di daftar, sebagai tempat tombol Batalkan."""
    for n, row in enumerate(rows, start=1):
        row.setdefault("n", n)
        row["fix"] = correction(row)
    active = [r for r in rows if not r.get("ignored")]
    groups = [{"key": key, "label": label, "count": counts.get(key, 0), "rows": [r for r in rows if r["category"] == key]}
              for key, label in CATEGORIES]
    return {
        "groups": [g for g in groups if g["rows"]],
        "figure": page_figure(sections, rows),
        "excerpts": page_excerpts(active),
        "first": [r for g in groups for r in g["rows"] if not r.get("ignored")][:3],
    }

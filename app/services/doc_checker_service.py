import io
import json
import re
from collections import Counter
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional, Set, Tuple
from docx import Document
from docx.oxml.ns import qn
from app.config import settings
from app.services.format_profile_service import FormatStandard, config_standard

# Konstanta Konversi Office Open XML (ECMA-376) sesuai Bab III Skripsi:
# 1 Inci = 2,54 cm = 72 Points (pt) = 1440 Twips = 914400 EMU
EMU_PER_TWIP = 635.0
TWIPS_PER_INCH = 1440.0
CM_PER_INCH = 2.54

# Nama produk/bahasa/framework/institusi yang dikecualikan dari wajib italic
# sesuai Pedoman Skripsi TI IBI KKG hal. 14 ("Seluruh istilah asing, kecuali nama, harus dicetak miring")
PROPER_NOUNS_EXEMPT: Set[str] = {
    "fastapi", "htmx", "tailwind", "tailwindcss", "python", "python-docx", "postgresql",
    "postgres", "pgvector", "sqlite", "mysql", "mariadb", "mongodb", "redis", "docker",
    "kubernetes", "linux", "ubuntu", "windows", "macos", "android", "ios", "microsoft",
    "word", "excel", "powerpoint", "office", "google", "gemini", "openai", "chatgpt",
    "meta", "llama", "ollama", "deepseek", "groq", "anthropic", "claude", "pydantic",
    "sqlalchemy", "jinja", "jinja2", "uvicorn", "starlette", "httpx", "numpy", "pandas",
    "pytorch", "tensorflow", "langchain", "pypdf", "javascript", "typescript", "react",
    "vue", "angular", "php", "laravel", "django", "flask", "kotlin", "jetpack", "compose",
    "java", "spring", "flutter", "bootstrap", "openapi", "swagger", "redoc", "github",
    "gitlab", "vscode", "mendeley", "zotero", "turnitin", "mermaid", "plantuml", "figma",
    "simta", "lulusin", "baak", "bak", "krs", "khs", "ipk", "sks", "nim", "sop", "rag", "llm",
    "nlp", "kbbi", "sus", "erd", "uml", "fod", "sdlc", "cbis", "dbms", "acid", "asgi",
    "wsgi", "dom", "spa", "hda", "ajax", "emu", "ecma", "iso", "ieee", "apa", "lppm",
    "umkm", "pkl", "spps", "rus", "kis", "ibikkg", "ibi", "kkg", "kwik", "kian", "gie",
    "times", "roman", "arial", "calibri", "cambria", "likert", "sonpedia", "pearson", "cengage",
    "springer", "elsevier", "arxiv", "acm", "jmir", "scopus", "sinta", "garuda",
    "pressman", "maxim", "coronel", "morris", "laudon", "traver", "jurafsky", "martin",
    "lewis", "shuster", "gao", "brooke", "hyzy", "powers", "manning", "canny", "gross",
    "bednarz", "milosz", "testiana", "benz", "delvi", "pamungkas", "fatkhudin", "jatmika",
    "pangestu", "prasetyo", "aulia", "haviana", "rasyid", "sugiarto", "albert", "voutama",
    "rachmad", "hersianty", "efendi", "defit", "hermawan", "parhusip", "soleman",
    "retnoningsih", "vandika", "anggraeni", "laia", "purba", "zufria", "edy",
}

# Kata yang tercatat di KBBI tetapi maknanya di KBBI BERBEDA dengan makna asingnya
# dalam konteks TI, sehingga tetap diperlakukan sebagai istilah asing (wajib italic).
#   - "email" di KBBI = lapisan enamel/glasir (padanan baku e-mail adalah "surel"/"pos-el")
#   - "cut" di KBBI = gelar bangsawan Aceh; "art"/"base" bukan serapan bermakna TI
#   - "using" di KBBI = nama suku di Banyuwangi
FOREIGN_DESPITE_KBBI: Set[str] = {"email", "e-mail", "cut", "art", "base", "using"}

# Kata Inggris yang juga lazim sebagai nama orang ("White, 2019"), sehingga hanya ditandai bila
# diikuti istilah asing lain ("black box", "white box")
FOREIGN_ONLY_IN_PHRASE: Set[str] = {"black", "white", "gray", "grey"}

# Kata penghubung bahasa Inggris yang ikut digabung bila berada di tengah frasa asing
ENGLISH_CONNECTORS: Set[str] = {"of", "and", "in", "for", "to", "on", "with", "by", "the", "a", "an"}


# Nama lembaga: "Stanford University", "University of Oxford"
INSTITUTION_NAME = re.compile(
    r"\b(?:(?:[A-Z][\w.-]*\s+){1,4}(?:University|Institute|College|Hospital)|(?:University|Institute|College) of [A-Z]\w+(?:\s+[A-Z]\w+)*)\b"
)

# Kata penunjuk nama. Setelah "PT", "Bapak", atau "bernama" hampir pasti nama; setelah "toko" atau "hotel"
# biasanya nama; setelah "aplikasi" atau "perusahaan" hanya bila kata penunjuknya berhuruf kecil, karena judul
# berhuruf kapital ("Aplikasi Mobile Learning") bukan nama.
_NAME_WORD = r"[A-Z][\w&'’-]*"
NAME_CUES = re.compile(
    r"\b(?:(?P<sure>PT|CV|UD|PD|Firma|Bapak|Ibu|Saudara|Saudari|Sdr|Sdri|Bpk|Dr|Prof|Jalan|Jl|[Bb]ernama)\.?"
    r"|(?P<place>(?i:toko|restoran|resto|rumah makan|kafe|kedai|warung|hotel|klinik|rumah sakit|apotek|salon|butik|bengkel"
    r"|yayasan|koperasi|sekolah|universitas|kampus|gedung|mal|perumahan|merek))"
    r"|(?P<thing>perusahaan|usaha|aplikasi|platform|perangkat lunak|situs|layanan|marketplace|startup))"
    rf"\s+[\"“‘']?(?P<name>{_NAME_WORD}(?:\s+(?:{_NAME_WORD}|of|and|the)){{0,5}})"
)
NAME_BEFORE_SUFFIX = re.compile(rf"\b(?P<name>{_NAME_WORD}(?:\s+{_NAME_WORD}){{0,4}}),?\s+(?:Tbk|Inc|Ltd|LLC|Corp|GmbH)\b")

# Rumus, kode, dan alamat bukan istilah bahasa: "=AVERAGE(J15:J20)", "SUMPRODUCT(", "print()", "index.html", "a@b.com"
CODE_TEXT = re.compile(
    r"=\s?[A-Za-z][\w.]*(?=\()|\b[A-Z][A-Z0-9.]+(?=\()|\b\w+(?=\(\))"
    r"|(?:https?://|www\.)\S+|\S+@\S+\.\w+|\b[\w-]+(?:\.[\w-]+)*\.(?:html?|css|js|ts|py|php|java|json|csv|xml|sql|pdf|docx?|xlsx?|pbix|com|org|net|id)\b"
)

# Kutipan sumber sesudah nama penulis: "Brown (2020)", "Brown, 2020", "Brown et al.", "Brown dan Hill (2020)"
CITATION_AFTER_NAME = re.compile(
    r"\s*(?:,?\s*\(?(?:19|20)\d{2}|,?\s*(?:et\.?\s*al|dkk)\b|,?\s*(?:&|dan|and)\s+[A-Z][\w.-]*,?\s*\(?(?:19|20)\d{2})"
)


def emu_to_twips(emu_val: Optional[int]) -> float:
    if emu_val is None:
        return 0.0
    return float(emu_val) / EMU_PER_TWIP


def twips_to_cm(twips_val: float) -> float:
    """Rumus Bab III: Nilai (cm) = (Nilai Twips / 1440) * 2.54"""
    return (twips_val / TWIPS_PER_INCH) * CM_PER_INCH


def emu_to_cm(emu_val: Optional[int]) -> float:
    return twips_to_cm(emu_to_twips(emu_val))


def within_tolerance(actual_cm: float, standard_cm: float, tol: float = settings.TOLERANCE_CM) -> bool:
    """Kondisi Valid Bab III: |Margin_Dokumen - Margin_Standar| <= 0.05 cm"""
    return abs(actual_cm - standard_cm) <= tol


def levenshtein_distance(s1: str, s2: str) -> int:
    if abs(len(s1) - len(s2)) > 2:
        return 3
    if len(s1) < len(s2):
        s1, s2 = s2, s1
    prev = list(range(len(s2) + 1))
    for i, c1 in enumerate(s1, start=1):
        curr = [i]
        for j, c2 in enumerate(s2, start=1):
            cost = 0 if c1 == c2 else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


@dataclass
class IssueItem:
    category: str          # 'Tata Letak', 'Font & Spasi', 'Typo KBBI', 'Istilah Asing'
    severity: str          # 'error' | 'warning'
    location: str
    found_value: str
    expected_standard: str
    suggestion: str
    context_snippet: str = ""
    anchor: Optional[int] = None  # urutan <w:p> di dalam <w:body>, untuk menandai naskah di browser


# Batas baris/lokasi yang ditampilkan per temuan gabungan. Jumlah seluruhnya selalu ikut ditulis.
MAX_LOCATIONS_SHOWN = 25


LOC_SEP = " › "
MAX_LOCATION_LEN = 100  # check_issues.location adalah VARCHAR(100)

_BAB_RE = re.compile(r"^BAB\s*[IVX]+\b", re.IGNORECASE)
_SUBBAB_RE = re.compile(r"^\d+(?:\.\d+)+\.?\s+\S")
_LETTER_SUBBAB_RE = re.compile(r"^[A-Z]\.\s+\S")
_TOC_LINE_RE = re.compile(r"(?:\.{3,}|…|\t)\s*[ivxlc\d]+\s*$", re.IGNORECASE)
_FRONT_BACK_TITLES = {
    "KATA PENGANTAR", "ABSTRAK", "ABSTRACT", "DAFTAR ISI", "DAFTAR TABEL", "DAFTAR GAMBAR",
    "DAFTAR LAMPIRAN", "DAFTAR PUSTAKA",
}
_LIST_TITLES = {"DAFTAR ISI", "DAFTAR TABEL", "DAFTAR GAMBAR", "DAFTAR LAMPIRAN"}
_TOC_STYLE_RE = re.compile(r"^(?:TOC \d|TABLE OF FIGURES)", re.IGNORECASE)
_BARE_BAB_RE = re.compile(r"BAB\s*[IVX]+:?", re.IGNORECASE)
# Nomor halaman yang hanya dipisah spasi; dipercaya hanya di dalam daftar isi, pada baris bab/subbab/judul
_LOOSE_PAGE_RE = re.compile(r"\s\d{1,3}$")
_LOOSE_FRONT_RE = re.compile(r"\s(?:\d{1,3}|[ivxlc]+)$", re.IGNORECASE)  # KATA PENGANTAR ii


def mark_toc_lines(rows: List[Tuple[str, str]]) -> List[bool]:
    """
    Menandai entri daftar isi, mis. "BAB I PENDAHULUAN ... 1", agar tidak dikira judul bab yang asli.
    rows: (teks paragraf, nama gaya) seluruh paragraf secara berurutan.
    """
    rows = [(raw.strip(), style) for raw, style in rows]

    def has_page(raw: str, style: str) -> bool:
        """Entri yang bentuknya jelas: gaya TOC Word, atau titik-titik/tab lalu nomor halaman."""
        return bool(_TOC_STYLE_RE.match(style)) or (
            bool(_TOC_LINE_RE.search(raw)) and not _BARE_BAB_RE.fullmatch(raw))

    flags: List[bool] = []
    in_toc = body_started = False
    for i, (raw, style) in enumerate(rows):
        if not raw:
            flags.append(False)
            continue
        is_bab = bool(_BAB_RE.match(raw))
        loose_re = _LOOSE_PAGE_RE if is_bab or _SUBBAB_RE.match(raw) else _LOOSE_FRONT_RE
        base = re.sub(r"\s+", " ", loose_re.sub("", _TOC_LINE_RE.sub("", raw))).rstrip(" .…").upper()
        is_title = is_bab or base in _FRONT_BACK_TITLES
        numbered = bool(_SUBBAB_RE.match(raw))
        entry = has_page(raw, style)
        if in_toc and not entry:
            entry = (is_title or numbered) and bool(loose_re.search(raw))
            if not entry and is_title and base not in _LIST_TITLES:
                # Judul bab di daftar isi kadang ditulis tanpa nomor halaman; baris sesudahnya tetap entri
                following = next(((r, s) for r, s in rows[i + 1:] if r), None)
                entry = following is not None and (
                    has_page(*following)
                    or bool(_SUBBAB_RE.match(following[0]) and _LOOSE_PAGE_RE.search(following[0])))
        elif entry and not _TOC_STYLE_RE.match(style):
            # Di luar daftar isi, tab lalu angka bisa saja teks biasa; hanya judul yang pasti entri
            entry = is_title
        flags.append(entry)
        if entry:
            in_toc = in_toc or not body_started
        elif is_title:
            in_toc = base in _LIST_TITLES
            body_started = body_started or is_bab
    return flags


def _shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:max(limit - 1, 1)].rstrip() + "…"


def make_location(chapter: str, sub: str, tail: str) -> str:
    """'BAB II TINJAUAN PUSTAKA › 2.1 Landasan Teori › paragraf ke-3', maksimal 100 karakter."""
    chapter = _shorten(chapter, 40)
    if sub:
        sub = _shorten(sub, MAX_LOCATION_LEN - len(chapter) - len(tail) - 2 * len(LOC_SEP))
    return LOC_SEP.join(part for part in (chapter, sub, tail) if part)


def make_excerpt(text: str, start: int = 0, end: int = 0, before: int = 55, after: int = 75) -> str:
    """Kutipan di sekitar text[start:end], dipotong di batas kata. Teks pendek dikembalikan utuh."""
    if len(text.strip()) <= 140:
        return text.strip()
    left = max(0, start - before)
    if left:
        space = text.find(" ", left, start)
        left = space + 1 if space != -1 else start
    right = min(len(text), end + after)
    if right < len(text):
        space = text.rfind(" ", end, right)
        right = space if space > left else right
    return ("…" if text[:left].strip() else "") + text[left:right].strip() + ("…" if text[right:].strip() else "")


def excerpt_parts(snippet: str, found_value: str) -> Dict[str, str]:
    """
    Memecah kutipan menjadi sebelum/kata/sesudah agar kata yang salah bisa ditandai, dan menyiapkan
    potongan teks yang persis ada di dokumen untuk ditempel ke kotak Ctrl+F di Word.
    """
    snippet = snippet or ""
    found = re.match(r"'(.+?)'(?: \(|$)", found_value or "")
    hit = None
    if found:
        # Frasa asing disimpan dengan spasi, padahal di dokumen bisa dipisah tanda hubung atau garis miring
        words = r"[\s/-]+".join(re.escape(w) for w in found.group(1).split())
        hit = re.search(rf"(?<!\w){words}(?!\w)", snippet, re.IGNORECASE)
    start, end = hit.span() if hit else (0, 0)

    # Kotak Find Word hanya mencocokkan satu baris tanpa tab
    core = re.sub(r"^(?:…|\.{3})|(?:…|\.{3})$", lambda m: " " * len(m.group(0)), snippet)
    segments = [m for m in re.finditer(r"[^\t\n\r\v\f]+", core) if m.group(0).strip()]
    seg = next((m for m in segments if m.start() <= start < m.end()), segments[0] if segments else None)
    find_text = ""
    if seg:
        left, right = seg.span()
        if right - left > 80:
            if hit and start - left > 30:
                space = core.find(" ", start - 30, start)
                left = space + 1 if space != -1 else start
            if right - left > 80:
                limit = min(right, max(left + 80, end))
                space = core.rfind(" ", max(end, left + 1), limit)
                right = space if space != -1 else limit
        find_text = core[left:right].strip().replace("^", "^^")  # ^ adalah kode khusus di Find Word
    return {"before": snippet[:start], "hit": snippet[start:end], "after": snippet[end:], "find_text": find_text}


# (nama kolom jumlah temuan, label, poin maksimal, potongan per temuan)
SCORE_RULES = (
    ("layout_issues", "Tata letak", 40.0, 8.0),
    ("font_spacing_issues", "Font dan spasi", 25.0, 2.5),
    ("typo_issues", "Ejaan KBBI", 20.0, 2.0),
    ("italic_issues", "Istilah asing", 15.0, 1.0),
)


def score_breakdown(counts: Dict[str, int]) -> List[Dict[str, Any]]:
    """Rincian skor kepatuhan (0-100). Dipakai menghitung skor sekaligus menjelaskannya di laporan."""
    return [
        {"label": label, "count": counts[key], "max": top, "per_issue": cut,
         "points": max(0.0, top - counts[key] * cut)}
        for key, label, top, cut in SCORE_RULES
    ]


def _summarize_places(locations: List[str]) -> str:
    """Ringkasan letak semua temuan gabungan: jumlah per bab."""
    if any(LOC_SEP not in loc for loc in locations):  # hasil versi lama: 'Paragraf 12'
        text = "No. " + ", ".join(loc.replace("Paragraf ", "") for loc in locations[:5])
        return text + (f", dan {len(locations) - 5} lainnya" if len(locations) > 5 else "")
    per_chapter = Counter(loc.split(LOC_SEP, 1)[0] for loc in locations)  # urutan kemunculan dipertahankan
    parts = [f"{name} ({n})" for name, n in list(per_chapter.items())[:4]]
    rest = len(per_chapter) - len(parts)
    return "; ".join(parts) + (f"; dan {rest} bagian lain" if rest else "")


def group_issues(issues: List[Dict[str, Any]], max_locations: int = MAX_LOCATIONS_SHOWN) -> List[Dict[str, Any]]:
    """
    Menggabungkan temuan Font & Spasi yang sama persis (nilai, standar, dan saran sama) menjadi satu
    baris tampilan. Temuan kategori lain tetap satu baris per temuan. Data asli tidak diubah.
    """
    rows: List[Dict[str, Any]] = []
    by_key: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for item in issues:
        key = (item["found_value"], item["expected_standard"], item["suggestion"])
        row = by_key.get(key) if item["category"] == "Font & Spasi" else None
        if row is None:
            row = {**item, "places": [], "locations": [], "anchors": []}
            rows.append(row)
            if item["category"] == "Font & Spasi":
                by_key[key] = row
        row["locations"].append(item["location"])
        row["anchors"].append(item.get("anchor"))
        if len(row["places"]) < max_locations:
            row["places"].append({
                "location": item["location"], "anchor": item.get("anchor"),
                **excerpt_parts(item.get("context_snippet") or "", item["found_value"]),
            })
    for row in rows:
        locations = row.pop("locations")
        row["count"] = len(locations)
        row["where"] = _summarize_places(locations) if len(locations) > 1 else locations[0]
    return rows


class DocumentQualityCheckerService:
    def __init__(self):
        self.nonstandard_map: Dict[str, str] = {}
        self.kbbi_words: Set[str] = set()
        # Leksikon lema KBBI lengkap (±74 ribu entri satu kata, termasuk kata serapan resmi
        # seperti "supervisor", "server", "token"). Dipakai untuk memastikan kata serapan yang
        # sudah baku TIDAK dituntut cetak miring dan tidak dianggap typo.
        self.kbbi_lemmas: Set[str] = set()
        self.foreign_terms: Set[str] = set()
        # Kosakata Inggris umum (tanpa lema KBBI), dan bagiannya yang juga lazim sebagai nama orang
        self.english_words: Set[str] = set()
        self.name_words: Set[str] = set()
        self.product_names_re: Optional[re.Pattern] = None
        self._loaded = False

    def load_dictionaries(self, force: bool = False) -> None:
        if self._loaded and not force:
            return
        if settings.KBBI_NONSTANDARD_PATH.exists():
            with open(settings.KBBI_NONSTANDARD_PATH, "r", encoding="utf-8") as f:
                self.nonstandard_map = {
                    k.lower(): v for k, v in json.load(f).items()
                }
        if settings.KBBI_COMMON_PATH.exists():
            with open(settings.KBBI_COMMON_PATH, "r", encoding="utf-8") as f:
                self.kbbi_words = {
                    line.strip().lower() for line in f if line.strip()
                }
        if settings.KBBI_LEMMA_PATH.exists():
            with open(settings.KBBI_LEMMA_PATH, "r", encoding="utf-8") as f:
                self.kbbi_lemmas = {
                    line.strip().lower() for line in f
                    if line.strip() and not line.startswith("#")
                }
        # Kata umum KBBI internal juga merupakan lema KBBI
        self.kbbi_lemmas |= self.kbbi_words
        if settings.FOREIGN_TERMS_PATH.exists():
            with open(settings.FOREIGN_TERMS_PATH, "r", encoding="utf-8") as f:
                self.foreign_terms = {
                    line.strip().lower() for line in f if line.strip()
                }
        for path, target in (
            (settings.ENGLISH_WORDS_PATH, "english_words"),
            (settings.ENGLISH_NAME_WORDS_PATH, "name_words"),
        ):
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    setattr(self, target, {
                        line.strip().lower() for line in f if line.strip() and not line.startswith("#")
                    })
        if settings.PRODUCT_NAMES_PATH.exists():
            with open(settings.PRODUCT_NAMES_PATH, "r", encoding="utf-8") as f:
                names = [line.strip() for line in f if line.strip() and not line.startswith("#")]
            # Nama terpanjang lebih dulu: "Google Cloud Platform" sebelum "Google Cloud"
            names.sort(key=len, reverse=True)
            if names:
                options = "|".join(r"\s+".join(re.escape(w) for w in n.split()) for n in names)
                self.product_names_re = re.compile(rf"(?<!\w)(?:{options})(?!\w)", re.IGNORECASE)
        self._loaded = True

    def _get_doc_default_font(self, doc: Document) -> Tuple[Optional[str], Optional[float]]:
        default_name = None
        default_size = None
        try:
            normal_style = doc.styles["Normal"]
            if normal_style.font.name:
                default_name = normal_style.font.name
            if normal_style.font.size:
                default_size = round(normal_style.font.size.pt, 1)
        except Exception:
            pass

        try:
            styles_el = doc.styles.element
            rpr_default = styles_el.find(f".//{qn('w:docDefaults')}/{qn('w:rPrDefault')}/{qn('w:rPr')}")
            if rpr_default is not None:
                if not default_name:
                    rfonts = rpr_default.find(qn("w:rFonts"))
                    if rfonts is not None:
                        default_name = rfonts.get(qn("w:ascii")) or rfonts.get(qn("w:hAnsi"))
                if not default_size:
                    sz = rpr_default.find(qn("w:sz"))
                    if sz is not None and sz.get(qn("w:val")):
                        default_size = round(int(sz.get(qn("w:val"))) / 2.0, 1)
        except Exception:
            pass

        return default_name, default_size

    def _resolve_style_font(self, style) -> Tuple[Optional[str], Optional[float]]:
        """Menelusuri rantai pewarisan style Word (style -> base_style -> ...)."""
        visited = set()
        name, size = None, None
        curr = style
        while curr is not None and id(curr) not in visited:
            visited.add(id(curr))
            if not name and curr.font and curr.font.name:
                name = curr.font.name
            if not size and curr.font and curr.font.size:
                size = round(curr.font.size.pt, 1)
            if name and size:
                break
            curr = getattr(curr, "base_style", None)
        return name, size

    def _resolve_run_font(
        self, run, paragraph, default_name: Optional[str], default_size: Optional[float]
    ) -> Tuple[str, Optional[float]]:
        name = run.font.name
        size = round(run.font.size.pt, 1) if run.font.size else None

        rpr = run._element.find(qn("w:rPr"))
        if rpr is not None:
            if not name:
                rfonts = rpr.find(qn("w:rFonts"))
                if rfonts is not None:
                    name = rfonts.get(qn("w:ascii")) or rfonts.get(qn("w:hAnsi"))
            if not size:
                sz = rpr.find(qn("w:sz"))
                if sz is not None and sz.get(qn("w:val")):
                    size = round(int(sz.get(qn("w:val"))) / 2.0, 1)

        if (not name or not size) and paragraph.style is not None:
            st_name, st_size = self._resolve_style_font(paragraph.style)
            name = name or st_name
            size = size or st_size

        name = name or default_name or "Tidak terdeteksi (Default Word)"
        size = size or default_size
        return name, size

    def _resolve_run_italic(self, run, paragraph) -> bool:
        """Membaca status italic secara akurat dari properti run, XML <w:i/>, hingga pewarisan style."""
        if run.italic is True:
            return True
        if run.italic is False:
            return False

        # Cek langsung XML <w:rPr><w:i/> (termasuk kasus <w:i w:val="0"/>)
        rpr = run._element.find(qn("w:rPr"))
        if rpr is not None:
            i_el = rpr.find(qn("w:i"))
            if i_el is not None:
                val = i_el.get(qn("w:val"))
                if val is None or val.lower() not in ("0", "false", "off"):
                    return True
                return False

        # Gaya huruf pada run (mis. "Emphasis") lebih kuat daripada gaya paragraf
        for style in (run.style, paragraph.style):
            visited = set()
            while style is not None and id(style) not in visited:
                visited.add(id(style))
                if style.font and style.font.italic is not None:
                    return bool(style.font.italic)
                style = getattr(style, "base_style", None)
        return False

    def _extract_xml_line_spacing(self, ppr_el) -> Optional[float]:
        if ppr_el is None:
            return None
        wsp = ppr_el.find(qn("w:spacing"))
        if wsp is None:
            return None
        line_val = wsp.get(qn("w:line"))
        if not line_val:
            return None
        try:
            line_num = float(line_val)
        except ValueError:
            return None
        rule = (wsp.get(qn("w:lineRule")) or "auto").lower()
        if rule == "auto":
            # Di OOXML, 240 twips = 1.0 spasi; 480 = 2.0 spasi; 360 = 1.5 spasi
            return round(line_num / 240.0, 2)
        # Untuk exact / atLeast: line_num dalam twips (20 twips = 1 pt; 12 pt = 1 spasi)
        return round((line_num / 20.0) / 12.0, 2)

    def _resolve_line_spacing(self, paragraph, doc: Document) -> Optional[float]:
        # 1. Cek langsung pada paragraf XML
        sp = self._extract_xml_line_spacing(paragraph._element.find(qn("w:pPr")))
        if sp is not None:
            return sp

        # 2. Cek via python-docx paragraph_format
        pf = paragraph.paragraph_format
        if pf.line_spacing is not None:
            if isinstance(pf.line_spacing, (int, float)):
                return round(float(pf.line_spacing), 2)
            try:
                return round(pf.line_spacing.pt / 12.0, 2)
            except Exception:
                pass

        # 3. Telusuri pewarisan style paragraf (style -> base_style -> Normal)
        curr = paragraph.style
        visited = set()
        while curr is not None and id(curr) not in visited:
            visited.add(id(curr))
            st_ppr = curr._element.find(qn("w:pPr")) if hasattr(curr, "_element") else None
            st_sp = self._extract_xml_line_spacing(st_ppr)
            if st_sp is not None:
                return st_sp
            if curr.paragraph_format and isinstance(curr.paragraph_format.line_spacing, (int, float)):
                return round(float(curr.paragraph_format.line_spacing), 2)
            curr = getattr(curr, "base_style", None)

        # 4. Fallback ke w:docDefaults/w:pPrDefault/w:pPr
        try:
            ppr_def = doc.styles.element.find(
                f".//{qn('w:docDefaults')}/{qn('w:pPrDefault')}/{qn('w:pPr')}"
            )
            def_sp = self._extract_xml_line_spacing(ppr_def)
            if def_sp is not None:
                return def_sp
        except Exception:
            pass
        return None

    def _build_locations(self, doc, toc_lines: List[bool]) -> Tuple[List[str], List[Tuple[str, str]]]:
        """
        Letak setiap paragraf (bab, subbab, paragraf ke-n di bawah judul itu) dan bab/subbab setiap
        tabel. "Paragraf 128" tidak bisa dicari di Word, sedangkan judul bab terlihat di dokumen.
        """
        para_locs: List[str] = []
        table_heads: List[Tuple[str, str]] = []
        paragraphs = iter(doc.paragraphs)  # anak langsung <w:body>, urutannya sama dengan perulangan ini
        chapter, sub, nth, title_pending = "Bagian awal", "", 0, False

        for el in doc.element.body.iterchildren():
            if el.tag == qn("w:tbl"):
                table_heads.append((chapter, sub))
                continue
            if el.tag != qn("w:p"):
                continue
            para = next(paragraphs)
            raw = para.text.strip()
            text = re.sub(r"\s+", " ", raw)
            if not text:
                para_locs.append("")
                continue
            style = (para.style.name or "") if para.style else ""
            n_words = len(text.split())
            toc_line = (
                toc_lines[len(para_locs)] or style.upper().startswith("TOC") or bool(_TOC_LINE_RE.search(raw))
            )
            is_title = not toc_line and n_words <= 20 and not text.endswith((".", ";", ","))

            if is_title and _BAB_RE.match(text):
                chapter, sub, nth = text, "", 0
                # "BAB I" dan judulnya sering ditulis dalam dua paragraf
                title_pending = re.fullmatch(r"BAB\s*[IVX]+:?", text, re.IGNORECASE) is not None
                para_locs.append(make_location(chapter, "", "judul bab"))
                continue
            if is_title and (
                text.upper() in _FRONT_BACK_TITLES
                or style == "Heading 1"
                or (text.startswith("LAMPIRAN") and n_words <= 10)
                or (title_pending and n_words <= 12 and text.isupper())
            ):
                chapter = f"{chapter} {text}" if title_pending else text
                sub, nth, title_pending = "", 0, False
                para_locs.append(make_location(chapter, "", "judul bab"))
                continue
            title_pending = False
            bold = all(r.bold for r in para.runs if r.text.strip())
            if is_title and (
                re.fullmatch(r"Heading [2-9]", style)
                or (n_words <= 14 and _SUBBAB_RE.match(text))
                or (n_words <= 14 and bold and _LETTER_SUBBAB_RE.match(text))
            ):
                sub, nth = text, 0
                para_locs.append(make_location(chapter, sub, "judul subbab"))
                continue
            nth += 1
            para_locs.append(make_location(chapter, sub, f"paragraf ke-{nth}"))
        return para_locs, table_heads

    def _build_char_italic_map(self, paragraph) -> Tuple[str, List[bool]]:
        """
        Merekonstruksi teks paragraf karakter-per-karakter beserta status italic-nya.
        Mencegah kata gagal terdeteksi apabila Microsoft Word memecah 1 kata ke beberapa <w:r> XML run
        (misalnya karena proofing error / spellcheck tag).
        """
        chars: List[str] = []
        italic_flags: List[bool] = []
        for run in paragraph.runs:
            rtext = run.text or ""
            if not rtext:
                continue
            is_it = self._resolve_run_italic(run, paragraph)
            for ch in rtext:
                chars.append(ch)
                italic_flags.append(is_it)
        return "".join(chars), italic_flags

    def _suggest_kbbi(self, token: str) -> Optional[str]:
        """
        Deteksi indikasi typo presisi tinggi (menghindari false positive pada kata baku Indonesia):
        1. Kesalahan huruf ganda tidak sengaja (misal: 'pendidikkan' -> 'pendidikan')
        2. Transposisi 2 huruf bersebelahan (misal: 'penelitain' -> 'penelitian', 'apliaksi' -> 'aplikasi')
        3. Kekurangan/kelebihan 1 huruf pada kata panjang >= 8 huruf yang mirip kata baku utama
        """
        if len(token) < 6 or not token.isalpha():
            return None

        # 1. Cek huruf ganda berurutan yang jika dikurangi 1 menjadi kata baku KBBI
        for i in range(len(token) - 1):
            if token[i] == token[i + 1]:
                candidate = token[:i] + token[i + 1:]
                if candidate in self.kbbi_words:
                    return candidate

        # 2. Cek transposisi 2 huruf bersebelahan (Damerau transposition)
        for i in range(len(token) - 1):
            if token[i] != token[i + 1]:
                swapped = token[:i] + token[i + 1] + token[i] + token[i + 2:]
                if swapped in self.kbbi_words:
                    return swapped

        # 3. Cek penghapusan/penyisipan 1 huruf khusus kata panjang (>= 8 huruf)
        #    Abaikan kata berakhiran infleksi produktif (-kan, -nya, -lah, -kah) agar tidak false positive
        if len(token) >= 8 and not token.endswith(("kan", "nya", "lah", "kah")):
            for word in self.kbbi_words:
                if abs(len(word) - len(token)) != 1:
                    continue
                if word[0] != token[0] or word[-1] != token[-1]:
                    continue
                if levenshtein_distance(token, word) == 1:
                    return word
        return None

    def is_kbbi_word(self, word: str) -> bool:
        """True jika kata tercatat sebagai lema/sublema KBBI (termasuk kata serapan resmi)."""
        w = word.lower()
        if w in FOREIGN_DESPITE_KBBI:
            return False
        return w in self.kbbi_lemmas

    def _is_foreign_candidate(self, tok: str) -> bool:
        tok_low = tok.lower()
        if len(tok_low) < 2:
            return False
        # Kata serapan resmi yang sudah tercatat di KBBI (mis. "Supervisor", "server", "token")
        # tidak wajib dicetak miring
        if self.is_kbbi_word(tok_low):
            return False
        # Abaikan akronim singkat kapital semua (API, XML, LLM, RAG, SKS, NIM, BAAK)
        if tok.isupper() and len(tok) <= 6:
            return False
        # Abaikan nama produk/bahasa/tokoh sesuai Pedoman Skripsi hal. 14 ("kecuali nama")
        if tok_low in PROPER_NOUNS_EXEMPT:
            return False
        # Abaikan kata baku Indonesia
        if tok_low in self.kbbi_words:
            return False
        if self._is_known_foreign(tok_low):
            # "Grace" atau "Brown" yang berhuruf kapital lebih sering nama orang
            return not self._is_name_like(tok)
        # Gabungan bertanda hubung: "image-based", "decision-making"
        parts = tok_low.split("-")
        return (
            len(parts) > 1
            and all(p in ENGLISH_CONNECTORS or self._is_known_foreign(p) or p in self.foreign_terms for p in parts)
            and any(self._is_known_foreign(p) and p not in ENGLISH_CONNECTORS for p in parts)
        )

    def _is_known_foreign(self, tok_low: str) -> bool:
        return not self.is_kbbi_word(tok_low) and (tok_low in self.foreign_terms or tok_low in self.english_words)

    def _is_name_like(self, tok: str) -> bool:
        return tok[:1].isupper() and tok.lower() in self.name_words

    def _is_weak_foreign(self, tok: str) -> bool:
        """
        Kata serapan KBBI yang juga terdaftar di kamus istilah asing (mis. "Server", "Main", "Input").
        Berdiri sendiri kata ini TIDAK wajib italic, tetapi bila berada di dalam frasa asing
        (mis. "Asynchronous Server Gateway Interface", "Main Success Path") kata ini ikut
        menjadi bagian frasa asing tersebut.
        """
        tok_low = tok.lower()
        return tok_low in FOREIGN_ONLY_IN_PHRASE or self._is_name_like(tok) or (
            len(tok_low) >= 2
            and tok_low in self.foreign_terms
            and tok_low not in PROPER_NOUNS_EXEMPT
            and self.is_kbbi_word(tok_low)
        )

    def _is_phrase_joiner(self, tok: str) -> bool:
        return tok.lower() in ENGLISH_CONNECTORS or self._is_weak_foreign(tok)

    def _collect_name_hints(self, texts: List[str]) -> Tuple[Optional[re.Pattern], Set[str]]:
        """
        Membaca seluruh dokumen sekali untuk mencari petunjuk nama.
        Mengembalikan pola nama yang ditemukan dan kata Inggris yang juga ditulis berhuruf kecil (berarti istilah).
        """
        lowercase: Set[str] = set()
        lowered_texts: List[str] = []
        for text in texts:
            words = re.findall(r"\b[A-Za-z][A-Za-z-]*\b", CODE_TEXT.sub(" ", text))
            foreign = [w for w in words if self._is_known_foreign(w.lower())]
            # Abstrak Inggris dan daftar pustaka tidak menunjukkan cara penulis memakai suatu istilah
            if len(foreign) * 5 > len(words) * 2 and len(words) > 8:
                continue
            lowercase.update(w for w in foreign if w.islower())
            lowered_texts.append(re.sub(r"\s+", " ", text))

        names: Set[str] = set()

        def is_foreign(word: str) -> bool:
            low = word.lower()
            return self._is_known_foreign(low) or low in FOREIGN_ONLY_IN_PHRASE

        for text in texts:
            hits = [(m, m.group("sure") is not None) for m in NAME_CUES.finditer(text)]
            hits += [(m, True) for m in NAME_BEFORE_SUFFIX.finditer(text)]
            for m, sure in hits:
                kept: List[str] = []
                for word in m.group("name").split():
                    # Nama berakhir pada kata Indonesia berikutnya: "Toko Happy Garden Menggunakan ..."
                    if any(map(is_foreign, kept)) and self.is_kbbi_word(word) and not self._is_weak_foreign(word):
                        break
                    kept.append(word)
                while kept and kept[-1].lower() in ENGLISH_CONNECTORS:
                    kept.pop()
                foreign = [w for w in kept if is_foreign(w)]
                if not foreign:
                    continue
                name = " ".join(kept)
                all_terms = all(w.lower() in self.foreign_terms for w in foreign)
                if not sure and (all_terms or any(name.lower() in t for t in lowered_texts)):
                    continue
                if len(kept) == 1 and all_terms:
                    # "PT Dashboard" tidak membuat semua "Dashboard" di dokumen menjadi nama
                    names.add(re.sub(r"\s+", " ", text[m.start():m.start("name")]) + name)
                else:
                    names.add(name)
        if not names:
            return None, lowercase
        options = "|".join(
            r"\s+".join(re.escape(w) for w in n.split()) for n in sorted(names, key=len, reverse=True)
        )
        return re.compile(rf"(?<!\w)(?:{options})(?!\w)"), lowercase

    def _scan_paragraph_language(
        self,
        paragraph,
        location: str,
        issues: List[IssueItem],
        check_italic: bool = True,
        check_typo: bool = True,
        names_re: Optional[re.Pattern] = None,
        lowercase_words: Set[str] = frozenset(),
    ) -> None:
        text = paragraph.text.strip()
        if not text:
            return
        raw = paragraph.text

        # --- A. Rule-Based NLP: Deteksi Typo & Kata Tidak Baku KBBI ---
        if check_typo:
            seen_typos: Set[str] = set()

            # 1. Cek frasa tidak baku multi-kata
            for nonstd, baku in self.nonstandard_map.items():
                hit = re.search(rf"\b{re.escape(nonstd)}\b", raw, re.IGNORECASE) if " " in nonstd else None
                if hit:
                    if nonstd not in seen_typos:
                        seen_typos.add(nonstd)
                        issues.append(IssueItem(
                            category="Typo KBBI",
                            severity="warning",
                            location=location,
                            found_value=f"'{nonstd}'",
                            expected_standard=f"'{baku}' (Baku KBBI)",
                            suggestion=f"Perbaiki penulisan '{nonstd}' menjadi '{baku}'.",
                            context_snippet=make_excerpt(raw, *hit.span()),
                        ))

            # 2. Cek kata tunggal (kamus tidak baku + indikasi typo jarak Levenshtein = 1)
            for word in re.finditer(r"\b[A-Za-z][A-Za-z-]*\b", raw):
                raw_tok = word.group(0)
                tok_low = raw_tok.lower()
                if len(tok_low) < 2 or tok_low in seen_typos:
                    continue
                if tok_low in self.nonstandard_map:
                    seen_typos.add(tok_low)
                    baku = self.nonstandard_map[tok_low]
                    issues.append(IssueItem(
                        category="Typo KBBI",
                        severity="warning",
                        location=location,
                        found_value=f"'{raw_tok}'",
                        expected_standard=f"'{baku}' (Baku KBBI)",
                        suggestion=f"Ganti kata tidak baku/typo '{raw_tok}' menjadi '{baku}'.",
                        context_snippet=make_excerpt(raw, *word.span()),
                    ))
                    continue

                if (
                    raw_tok.islower()
                    and tok_low not in self.kbbi_words
                    and tok_low not in self.kbbi_lemmas
                    and not self._is_known_foreign(tok_low)
                    and tok_low not in self.foreign_terms
                    and tok_low not in PROPER_NOUNS_EXEMPT
                    and len(tok_low) >= 6
                ):
                    suggestion_word = self._suggest_kbbi(tok_low)
                    if suggestion_word and suggestion_word != tok_low:
                        seen_typos.add(tok_low)
                        issues.append(IssueItem(
                            category="Typo KBBI",
                            severity="warning",
                            location=location,
                            found_value=f"'{raw_tok}' (indikasi typo)",
                            expected_standard=f"Kemungkinan: '{suggestion_word}'",
                            suggestion=f"Periksa ejaan '{raw_tok}'; kemungkinan maksud Anda adalah '{suggestion_word}'.",
                            context_snippet=make_excerpt(raw, *word.span()),
                        ))

        # --- B. Rule-Based NLP: Validasi Cetak Miring (Italic) Istilah Asing ---
        # Menggunakan peta italic level-karakter sehingga akurat meski Word memecah 1 kata ke beberapa run!
        if check_italic:
            full_text, italic_flags = self._build_char_italic_map(paragraph)
            if not full_text:
                return
            # Nama produk diperlakukan seperti teks yang sudah miring: tidak ditandai dan memutus frasa
            for pattern in filter(None, (self.product_names_re, INSTITUTION_NAME, names_re)):
                for name in pattern.finditer(full_text):
                    if name.group(0)[0].isupper():
                        italic_flags[name.start():name.end()] = [True] * (name.end() - name.start())

            for code in CODE_TEXT.finditer(full_text):
                italic_flags[code.start():code.end()] = [True] * (code.end() - code.start())

            # Ambil seluruh token kata beserta posisi span-nya
            matches = list(re.finditer(r"\b[A-Za-z][A-Za-z-]*\b", full_text))
            n = len(matches)
            idx = 0
            seen_phrases: Set[str] = set()

            while idx < n:
                m = matches[idx]
                tok = m.group(0)
                span_flags = italic_flags[m.start():m.end()]
                is_tok_italic = bool(span_flags) and all(span_flags)

                def _next_is_strong(k: int, prev_end: int) -> bool:
                    """True jika token ke-k dipisah spasi/tanda hubung, belum italic, dan istilah asing murni."""
                    if k >= n:
                        return False
                    nm = matches[k]
                    if not re.fullmatch(r"[\s/-]+", full_text[prev_end:nm.start()]):
                        return False
                    nflags = italic_flags[nm.start():nm.end()]
                    if nflags and all(nflags):
                        return False
                    return self._is_foreign_candidate(nm.group(0))

                starts_phrase = self._is_foreign_candidate(tok) or (
                    self._is_weak_foreign(tok)
                    and (tok[:1].isupper() or tok.lower() in FOREIGN_ONLY_IN_PHRASE)
                    and _next_is_strong(idx + 1, m.end())
                )
                if not is_tok_italic and starts_phrase:
                    # Gabungkan istilah asing yang berurutan (misal: "Software Development Life Cycle")
                    phrase_tokens = [tok]
                    end_pos = m.end()
                    j = idx + 1
                    while j < n:
                        nxt = matches[j]
                        between = full_text[end_pos:nxt.start()]
                        # Hanya gabungkan jika dipisah spasi atau tanda hubung/garis miring
                        if not re.fullmatch(r"[\s/-]+", between):
                            break
                        nxt_tok = nxt.group(0)
                        nxt_flags = italic_flags[nxt.start():nxt.end()]
                        nxt_italic = bool(nxt_flags) and all(nxt_flags)
                        if nxt_italic:
                            break
                        if self._is_foreign_candidate(nxt_tok):
                            phrase_tokens.append(nxt_tok)
                            end_pos = nxt.end()
                            j += 1
                        elif self._is_phrase_joiner(nxt_tok) and (
                            _next_is_strong(j + 1, nxt.end())
                            # Dua penyambung berurutan: "Early Diagnosis of Canine Skin"
                            or (
                                j + 2 < n
                                and self._is_phrase_joiner(matches[j + 1].group(0))
                                and re.fullmatch(r"[\s/-]+", full_text[nxt.end():matches[j + 1].start()])
                                and _next_is_strong(j + 2, matches[j + 1].end())
                            )
                        ):
                            phrase_tokens.append(nxt_tok)
                            end_pos = nxt.end()
                            j += 1
                        else:
                            break

                    phrase = " ".join(phrase_tokens)
                    phrase_key = phrase.lower()
                    # Nama penulis di kutipan ("Street, 2020") bukan istilah asing
                    is_author = len(phrase_tokens) == 1 and tok[:1].isupper() and CITATION_AFTER_NAME.match(full_text, end_pos)
                    # Satu kata umum berhuruf kapital biasanya nama ("Ozone Grafika"). Istilah di kamus khusus
                    # ("Dashboard"), kata yang di bagian lain ditulis berhuruf kecil, dan gabungan dua kata
                    # atau lebih tetap ditandai.
                    is_name = (
                        len(phrase_tokens) == 1
                        and tok[:1].isupper()
                        and tok.lower() in self.english_words
                        and tok.lower() not in self.foreign_terms
                        and tok.lower() not in lowercase_words
                    )
                    if phrase_key not in seen_phrases and not is_author and not is_name:
                        seen_phrases.add(phrase_key)
                        # full_text tidak memuat teks hyperlink; kutip dari teks lengkap bila berbeda
                        source, at = full_text, m.start()
                        if full_text != raw:
                            same = re.search(rf"\b{re.escape(full_text[m.start():end_pos])}\b", raw)
                            if same:
                                source, at = raw, same.start()
                        issues.append(IssueItem(
                            category="Istilah Asing",
                            severity="warning",
                            location=location,
                            found_value=f"'{phrase}' (belum dicetak miring)",
                            expected_standard=f"*{phrase}* (Cetak Miring / Italic)",
                            suggestion=f"Format istilah asing '{phrase}' dengan cetak miring (Italic / Ctrl+I) sesuai Pedoman IBI KKG.",
                            context_snippet=make_excerpt(source, at, at + end_pos - m.start()),
                        ))
                    idx = j
                else:
                    idx += 1

    def analyze_docx(
        self, file_bytes: bytes, filename: str, doc_type: str = "skripsi",
        standard: Optional[FormatStandard] = None,
    ) -> Dict[str, Any]:
        self.load_dictionaries()
        doc_type = "magang" if doc_type == "magang" else "skripsi"
        std_fmt = standard or config_standard()
        tol = std_fmt.tolerance_cm
        tol_label = f"±{tol:g}".replace(".", ",") + " cm"
        doc = Document(io.BytesIO(file_bytes))
        issues: List[IssueItem] = []
        names_re, lowercase_words = self._collect_name_hints([
            "".join(t.text or "" for t in p.iter(qn("w:t"))) for p in doc.element.body.iter(qn("w:p"))
        ])

        allowed_fonts = {f.lower() for f in std_fmt.fonts_for(doc_type)}
        allowed_fonts_label = " / ".join(std_fmt.fonts_for(doc_type))

        # =====================================================================
        # 1. VALIDASI TATA LETAK FISIK (Ukuran Kertas A4 & Margin via XML Twips)
        # =====================================================================
        section_summaries = []
        for s_idx, sec in enumerate(doc.sections, start=1):
            loc = f"Section {s_idx}"
            width_cm = round(emu_to_cm(sec.page_width), 2)
            height_cm = round(emu_to_cm(sec.page_height), 2)
            left_cm = round(emu_to_cm(sec.left_margin), 2)
            right_cm = round(emu_to_cm(sec.right_margin), 2)
            top_cm = round(emu_to_cm(sec.top_margin), 2)
            bottom_cm = round(emu_to_cm(sec.bottom_margin), 2)

            portrait_ok = within_tolerance(width_cm, settings.PAPER_A4_WIDTH_CM, tol) and within_tolerance(
                height_cm, settings.PAPER_A4_HEIGHT_CM, tol
            )
            # Halaman lanskap (mis. untuk tabel/gambar lebar) tetap A4 bila dimensinya tertukar
            landscape = width_cm > height_cm
            landscape_ok = within_tolerance(width_cm, settings.PAPER_A4_HEIGHT_CM, tol) and within_tolerance(
                height_cm, settings.PAPER_A4_WIDTH_CM, tol
            )
            paper_ok = portrait_ok or landscape_ok

            if landscape:
                # Saat halaman diputar 90 derajat, sisi jilid (3 cm) berpindah ke atas atau bawah.
                std = {"left": std_fmt.margin_top_cm, "right": std_fmt.margin_bottom_cm}
                binding_top = within_tolerance(top_cm, std_fmt.margin_left_cm, tol) and within_tolerance(
                    bottom_cm, std_fmt.margin_right_cm, tol)
                binding_bottom = within_tolerance(bottom_cm, std_fmt.margin_left_cm, tol) and within_tolerance(
                    top_cm, std_fmt.margin_right_cm, tol)
                left_ok = within_tolerance(left_cm, std["left"], tol)
                right_ok = within_tolerance(right_cm, std["right"], tol)
                top_ok = bottom_ok = binding_top or binding_bottom
                std_left, std_right = std["left"], std["right"]
                std_top = std_bottom = f"{std_fmt.margin_left_cm}/{std_fmt.margin_right_cm}"
                std_vertical = [std_fmt.margin_left_cm, std_fmt.margin_right_cm]
                sec_std = {"left": [std_left], "right": [std_right], "top": std_vertical, "bottom": std_vertical}
            else:
                left_ok = within_tolerance(left_cm, std_fmt.margin_left_cm, tol)
                right_ok = within_tolerance(right_cm, std_fmt.margin_right_cm, tol)
                top_ok = within_tolerance(top_cm, std_fmt.margin_top_cm, tol)
                bottom_ok = within_tolerance(bottom_cm, std_fmt.margin_bottom_cm, tol)
                std_left, std_right = std_fmt.margin_left_cm, std_fmt.margin_right_cm
                std_top, std_bottom = std_fmt.margin_top_cm, std_fmt.margin_bottom_cm
                sec_std = {"left": [std_left], "right": [std_right], "top": [std_top], "bottom": [std_bottom]}

            section_summaries.append({
                "section": s_idx,
                "paper": f"{width_cm} x {height_cm} cm" + (" (lanskap)" if landscape else ""),
                "paper_ok": paper_ok,
                "left_cm": left_cm, "left_ok": left_ok,
                "right_cm": right_cm, "right_ok": right_ok,
                "top_cm": top_cm, "top_ok": top_ok,
                "bottom_cm": bottom_cm, "bottom_ok": bottom_ok,
                "landscape": landscape,
                "std": sec_std,
            })

            if not paper_ok:
                issues.append(IssueItem(
                    category="Tata Letak",
                    severity="error",
                    location=loc,
                    found_value=f"{width_cm} cm × {height_cm} cm",
                    expected_standard=f"A4 ({settings.PAPER_A4_WIDTH_CM} cm × {settings.PAPER_A4_HEIGHT_CM} cm, {tol_label})",
                    suggestion=f"Ubah Page Setup > Size menjadi A4 (21 × 29,7 cm) sesuai {std_fmt.name}.",
                ))

            margin_checks = [
                ("Margin Kiri", left_cm, std_left, left_ok),
                ("Margin Kanan", right_cm, std_right, right_ok),
                ("Margin Atas", top_cm, std_top, top_ok),
                ("Margin Bawah", bottom_cm, std_bottom, bottom_ok),
            ]
            for label, actual, std, ok in margin_checks:
                if not ok:
                    issues.append(IssueItem(
                        category="Tata Letak",
                        severity="error",
                        location=f"{loc} ({label})",
                        found_value=f"{actual} cm",
                        expected_standard=f"{std} cm ({tol_label})",
                        suggestion=f"Sesuaikan {label} di Layout > Margins menjadi {std} cm.",
                    ))

        # =====================================================================
        # 2. VALIDASI FONT, SPASI, TYPO KBBI & ISTILAH ASING PADA PARAGRAF
        # =====================================================================
        default_font_name, default_font_size = self._get_doc_default_font(doc)
        total_paragraphs = 0
        total_words = 0

        # Deteksi zona dokumen agar Cover, Daftar Isi, Daftar Pustaka, dan Abstract Inggris tidak memicu false positive
        in_toc = False
        in_references = False
        in_english_abstract = False
        body_started = False
        preface_started = False
        toc_lines = mark_toc_lines([(p.text, (p.style.name or "") if p.style else "") for p in doc.paragraphs])
        para_locs, table_heads = self._build_locations(doc, toc_lines)
        # Browser menghitung urutan yang sama lewat getElementsByTagNameNS (lihat static/js/naskah.js)
        order = {p: n for n, p in enumerate(doc.element.body.iter(qn("w:p")))}

        def set_anchor(first: int, para) -> None:
            for item in issues[first:]:
                item.anchor = order.get(para._p)

        for p_idx, para in enumerate(doc.paragraphs, start=1):
            text = para.text.strip()
            if not text:
                continue
            first_issue = len(issues)
            total_paragraphs += 1
            words_in_para = re.findall(r"[A-Za-z0-9'-]+", text)
            total_words += len(words_in_para)
            upper_norm = re.sub(r"\s+", " ", text.upper())

            # Entri daftar isi bukan awal bab dan bukan teks naskah
            if toc_lines[p_idx - 1]:
                continue

            # Deteksi perpindahan zona dokumen
            if upper_norm.startswith("KATA PENGANTAR") or upper_norm == "ABSTRAK":
                preface_started = True
                in_toc = False
                in_english_abstract = False
                continue
            if upper_norm in _LIST_TITLES:
                in_toc = True
                continue
            if upper_norm == "ABSTRACT":
                in_english_abstract = True
                in_toc = False
                continue
            if re.match(r"^BAB\s*[IVX]+\b", upper_norm):
                body_started = True
                preface_started = True
                in_toc = False
                in_english_abstract = False
                in_references = False
                continue
            if upper_norm.startswith("DAFTAR PUSTAKA"):
                in_references = True
                in_toc = False
                in_english_abstract = False
                continue

            if in_toc or in_references or in_english_abstract:
                continue

            style_name = (para.style.name or "") if para.style else ""
            is_heading = (
                "Heading" in style_name
                or "TOC" in style_name
                or re.match(r"^BAB\s*[IVX]+\b", upper_norm) is not None
                or len(words_in_para) <= 6
            )

            # --- 2a. Validasi Font & Ukuran Huruf ---
            para_bad_fonts = set()
            para_bad_sizes = set()
            first_bad = {}  # posisi run pertama yang bermasalah, agar kutipannya tepat
            offset = 0
            for run in para.runs:
                run_start = offset
                offset += len(run.text or "")
                if not run.text or not run.text.strip():
                    continue
                fname, fsize = self._resolve_run_font(run, para, default_font_name, default_font_size)
                if fname and fname.lower() not in allowed_fonts and "Tidak terdeteksi" not in fname:
                    para_bad_fonts.add(fname)
                    first_bad.setdefault("font", run_start)
                if fsize is not None and not is_heading and abs(fsize - std_fmt.font_size_pt) > 0.5:
                    if body_started:
                        para_bad_sizes.add(fsize)
                        first_bad.setdefault("size", run_start)

            if para_bad_fonts:
                issues.append(IssueItem(
                    category="Font & Spasi",
                    severity="warning",
                    location=para_locs[p_idx - 1],
                    found_value=f"Jenis font: {', '.join(sorted(para_bad_fonts))}",
                    expected_standard=allowed_fonts_label,
                    suggestion=f"Ganti jenis huruf paragraf ini menjadi {allowed_fonts_label} sesuai {std_fmt.name}.",
                    context_snippet=make_excerpt(para.text, first_bad["font"], first_bad["font"], 0, 140),
                ))

            if para_bad_sizes:
                sizes_str = ", ".join(f"{s:g} pt" for s in sorted(para_bad_sizes))
                issues.append(IssueItem(
                    category="Font & Spasi",
                    severity="warning",
                    location=para_locs[p_idx - 1],
                    found_value=f"Ukuran font: {sizes_str}",
                    expected_standard=f"{std_fmt.font_size_pt:g} pt",
                    suggestion=f"Ubah ukuran huruf teks isi utama menjadi {std_fmt.font_size_pt:g} pt.",
                    context_snippet=make_excerpt(para.text, first_bad["size"], first_bad["size"], 0, 140),
                ))

            # --- 2b. Validasi Jarak Spasi Baris (pada isi utama Bab I-V) ---
            if body_started and not is_heading and len(words_in_para) >= 18:
                sp = self._resolve_line_spacing(para, doc)
                is_quote = text.startswith('"') or text.startswith("“")
                if sp is not None and not is_quote and not (std_fmt.line_spacing - 0.15 <= sp <= std_fmt.line_spacing + 0.15):
                    issues.append(IssueItem(
                        category="Font & Spasi",
                        severity="warning",
                        location=para_locs[p_idx - 1],
                        found_value=f"Spasi baris: {sp} spasi",
                        expected_standard=f"{std_fmt.line_spacing:g} spasi (isi utama)",
                        suggestion=f"Atur Line Spacing paragraf isi menjadi {std_fmt.line_spacing:g} spasi.",
                        context_snippet=make_excerpt(para.text, after=140),
                    ))

            # --- 2c. Validasi Typo KBBI & Italic Istilah Asing ---
            # Typo dicek di seluruh dokumen (termasuk sampul & kata pengantar),
            # sedangkan Italic dicek mulai Kata Pengantar / Bab I dan tidak pada judul pendek/ALL CAPS
            is_all_caps_title = text.isupper() and len(words_in_para) <= 25
            allow_italic_check = (body_started or preface_started) and not is_all_caps_title
            self._scan_paragraph_language(
                paragraph=para,
                location=para_locs[p_idx - 1],
                issues=issues,
                check_italic=allow_italic_check,
                check_typo=True,
                names_re=names_re,
                lowercase_words=lowercase_words,
            )
            set_anchor(first_issue, para)

        # =====================================================================
        # 3. VALIDASI KEBAHASAAN & FONT DI DALAM TABEL (.docx tables)
        # =====================================================================
        for t_idx, (table, head) in enumerate(zip(doc.tables, table_heads), start=1):
            seen_cells: set = set()  # menyimpan elemen <w:tc> (objek lxml tetap hidup -> identitas stabil)
            for r_idx, row in enumerate(table.rows, start=1):
                for c_idx, cell in enumerate(row.cells, start=1):
                    # Sel gabungan (merge) dikembalikan berulang oleh python-docx; periksa sekali saja
                    if cell._tc in seen_cells:
                        continue
                    seen_cells.add(cell._tc)
                    for para in cell.paragraphs:
                        ctext = para.text.strip()
                        if len(ctext) < 4:
                            continue
                        first_issue = len(issues)
                        loc = make_location(*head, f"tabel ke-{t_idx}, baris {r_idx}, kolom {c_idx}")
                        self._scan_paragraph_language(
                            paragraph=para,
                            location=loc,
                            issues=issues,
                            check_italic=True,
                            check_typo=True,
                            names_re=names_re,
                            lowercase_words=lowercase_words,
                        )
                        set_anchor(first_issue, para)

        # Hitung metrik ringkasan
        layout_issues = sum(1 for i in issues if i.category == "Tata Letak")
        font_spacing_issues = sum(1 for i in issues if i.category == "Font & Spasi")
        typo_issues = sum(1 for i in issues if i.category == "Typo KBBI")
        italic_issues = sum(1 for i in issues if i.category == "Istilah Asing")
        total_issues = len(issues)

        compliance_score = round(sum(part["points"] for part in score_breakdown({
            "layout_issues": layout_issues, "font_spacing_issues": font_spacing_issues,
            "typo_issues": typo_issues, "italic_issues": italic_issues,
        })), 1)

        return {
            "filename": filename,
            "doc_type": doc_type,
            "profile_name": std_fmt.name,
            "total_paragraphs": total_paragraphs,
            "total_words": total_words,
            "total_issues": total_issues,
            "layout_issues": layout_issues,
            "font_spacing_issues": font_spacing_issues,
            "typo_issues": typo_issues,
            "italic_issues": italic_issues,
            "compliance_score": compliance_score,
            "default_font": f"{default_font_name or 'N/A'} ({default_font_size or 'N/A'} pt)",
            "sections": section_summaries,
            # Tanpa judul "BAB I", ukuran font dan spasi isi tidak diperiksa; laporan harus mengatakannya
            "body_detected": body_started,
            # Disimpan bersama hasil agar laporan lama tetap benar walau Admin mengubah profil kemudian
            "standard": {
                "paper_width_cm": settings.PAPER_A4_WIDTH_CM,
                "paper_height_cm": settings.PAPER_A4_HEIGHT_CM,
                "margin_left_cm": std_fmt.margin_left_cm,
                "margin_right_cm": std_fmt.margin_right_cm,
                "margin_top_cm": std_fmt.margin_top_cm,
                "margin_bottom_cm": std_fmt.margin_bottom_cm,
                "tolerance_cm": tol,
            },
            "issues": [asdict(i) for i in issues],
        }


doc_checker_service = DocumentQualityCheckerService()

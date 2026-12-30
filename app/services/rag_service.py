import asyncio
import json
import math
import re
import time
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple
import httpx
import numpy as np
from sqlalchemy.orm import Session
from app.config import settings
from app.models import KnowledgeChunk
from app.services.llm_guard import (
    CircuitBreaker,
    LLMUnavailable,
    RETRYABLE_STATUS,
    backoff_delay,
    retry_after_seconds,
)

INDONESIAN_STOPWORDS = {
    "yang", "dan", "di", "ke", "dari", "pada", "untuk", "dengan", "adalah", "ini", "itu",
    "atau", "juga", "oleh", "sebagai", "dalam", "tidak", "akan", "dapat", "harus", "bisa",
    "ada", "saya", "aku", "kami", "kita", "anda", "kamu", "mereka", "nya", "tersebut",
    "agar", "karena", "jika", "bila", "apabila", "saat", "ketika", "secara", "telah",
    "sudah", "belum", "masih", "lebih", "sangat", "hanya", "saja", "apa", "bagaimana",
    "berapa", "kapan", "dimana", "siapa", "mengapa", "tolong", "jelaskan", "sebutkan",
    "kasih", "tahu", "dong", "ya", "kah", "pun", "lah", "para", "setiap", "suatu",
    "sebuah", "bagi", "tentang", "mengenai", "serta", "maupun", "namun", "tetapi", "tapi",
}

SYNONYM_MAP = {
    "sidang": ["ujian", "skripsi", "pendadaran"],
    "sks": ["persyaratan", "syarat", "128"],
    "ipk": ["persyaratan", "syarat", "2,00"],
    "margin": ["batas", "pengetikan", "pias", "kiri", "kanan", "atas", "bawah"],
    "font": ["huruf", "times", "roman", "arial", "12"],
    "spasi": ["jarak", "baris", "2"],
    "cover": ["sampul", "softcover", "hardcover", "warna"],
    "plagiasi": ["plagiarisme", "20%", "turnitin"],
    "m1": ["m-1", "realisasi", "mingguan"],
    "m2": ["m-2", "penilaian", "supervisor", "amplop"],
    "m5": ["m-5", "kartu", "magang"],
    "m6": ["m-6", "jadwal", "kuliah"],
    "spps": ["perpanjangan", "lewat", "semester"],
    "bimbingan": ["kartu", "pembimbing", "pertemuan", "minimal"],
    "seminar": ["workshop", "pertemuan", "sertifikat", "luring", "offline"],
    "poster": ["a2", "art", "paper"],
    "jurnal": ["naskah", "ringkas", "lppm"],
    "foto": ["pasfoto", "almamater", "3x4", "4x6"],
    "nilai": ["bobot", "penilaian", "25%", "30%", "45%"],
    "jam": ["durasi", "160"],
    "kuliah": ["pertemuan", "uts", "penalti"],
    "syarat": ["persyaratan", "ketentuan"],
    "ganti": ["perubahan", "mengubah"],
    "durasi": ["160", "jam"],
}

# Kata umum dalam pertanyaan yang tidak menunjukkan topik; tidak ikut dinilai saat memeriksa kecocokan
QUERY_FILLER = {
    "cara", "apakah", "boleh", "ambil", "mengambil", "perlu", "butuh", "kali", "lama", "mana", "ingin", "mau",
    "halo", "hai", "terima", "perbedaan", "beda", "jenis", "minimal", "maksimal", "batas", "kalau", "gimana", "terus", "lalu", "tadi",
    "prodi", "program", "studi", "teknik", "informatika", "sistem", "informasi", "ibi", "kkg", "kwik", "kian", "gie",
    "pedoman", "aturan", "ketentuan", "laporan", "kerja", "mahasiswa", "info",
}
CATEGORY_WORDS = {
    "magang": ["magang", "m-1", "m1", "m-2", "m2", "m-5", "m5", "m-6", "m6", "supervisor", "160 jam"],
    "skripsi": ["skripsi", "sidang", "proposal", "plagiasi", "spps", "poster", "naskah ringkas", "128 sks", "tugas akhir"],
}
CATEGORY_LABEL = {"magang": "Magang", "skripsi": "Skripsi"}
# Penanda pertanyaan lanjutan: 'kalau untuk magang?', 'syaratnya apa?', 'formulir itu di mana?'
FOLLOW_UP_RE = re.compile(
    r"^\s*(kalau|kalo|bagaimana dengan|gimana dengan|terus|lalu|trus|dan|untuk|yang)\b"
    r"|(?<!apa )\b(itu|tersebut|tadi)\b|\b(?!hanya|tanya|punya|biasanya)\w{3,}nya\b", re.I)

# Tingkat kecocokan antara pertanyaan dan potongan pedoman (mode lokal)
MATCH_FOUND, MATCH_NEAR, MATCH_NONE = "cocok", "mendekati", "tidak_ada"


def tokenize(text: str) -> List[str]:
    text = text.lower()
    text = re.sub(r"[^a-z0-9%.,-]+", " ", text)
    tokens = []
    for tok in text.split():
        tok = tok.strip(".,-")
        if len(tok) < 2 or tok in INDONESIAN_STOPWORDS:
            continue
        tokens.append(tok)
    return tokens


def stem(tok: str) -> str:
    """Pemotong imbuhan ringan, hanya untuk memeriksa kecocokan kata (tidak mengubah bobot TF-IDF)."""
    for suf in ("nya", "kan", "an", "i"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 4:
            tok = tok[: -len(suf)]
            break
    for pre in ("meng", "meny", "mem", "men", "peng", "peny", "pem", "pen", "per", "ber", "ter", "me", "pe", "di", "ke"):
        if tok.startswith(pre) and len(tok) - len(pre) >= 4:
            return tok[len(pre):]
    return tok


def detect_category(text: str) -> Optional[str]:
    """Kategori pedoman yang disebut dalam teks; None bila tidak disebut atau keduanya disebut."""
    low = text.lower()
    found = [c for c, words in CATEGORY_WORDS.items()
             if any(re.search(rf"(?<![a-z0-9]){re.escape(w)}", low) for w in words)]
    return found[0] if len(found) == 1 else None


def chunk_kind(text: str) -> str:
    """'daftar_isi' | 'formulir' | 'isi'. Daftar isi dan formulir kosong bukan jawaban atas pertanyaan."""
    if not text:
        return "isi"
    if re.match(r"\s*\d{0,3}\s*(contoh|format)\s+(cover|lembar|surat|kartu|formulir|pengumuman|halaman sampul)\b", text, re.I):
        return "formulir"
    if len(re.sub(r"\s+", " ", text)) < 60:  # halaman pembatas, mis. 'LAMPIRAN DAN FORMULIR'
        return "formulir"
    filler = sum(len(m) for m in re.findall(r"[.\u2026_]{3,}", text)) / len(text)
    if filler >= 0.5:
        return "daftar_isi"
    blanks = len(re.findall(r"[.\u2026_]{4,}|\u2026{2,}", text))
    empty_fields = len(re.findall(r":\s*(?=[A-Z(][\w./ -]{2,40}:)", text))
    if filler >= 0.12 or (len(text) < 950 and (blanks >= 8 or empty_fields >= 6)):
        return "formulir"
    return "isi"


def query_tokens(query: str) -> List[str]:
    """Token pertanyaan tanpa akhiran '-nya' ('spasinya' -> 'spasi')."""
    toks = [t[:-3] if t.endswith("nya") and len(t) >= 7 else t for t in tokenize(query)]
    return [t for t in toks if t not in INDONESIAN_STOPWORDS]


def query_keywords(query: str) -> List[str]:
    """Kata kunci pertanyaan tanpa kata umum dan nama kategori."""
    return [t for t in dict.fromkeys(query_tokens(query))
            if t not in QUERY_FILLER and t not in CATEGORY_LABEL]


def keyword_coverage(query: str, chunk: Dict[str, Any]) -> float:
    """Bagian kata kunci pertanyaan (atau padanannya) yang benar-benar ada di potongan pedoman: 0..1."""
    keys = query_keywords(query)
    if not keys:
        return 0.5 if detect_category(query) else 0.0
    words = set(tokenize(f"{chunk.get('section', '')} {chunk.get('content', '')}"))
    stems = {stem(w) for w in words}
    hit = sum(
        1 for k in keys
        if k in words or stem(k) in stems or any(s in words for s in SYNONYM_MAP.get(k, []) if not s[0].isdigit())
    )
    return hit / len(keys)


def match_level(query: str, chunk: Dict[str, Any], similarity: float) -> str:
    """
    Skor cosine saja tidak dapat memisahkan pertanyaan yang terjawab dari yang tidak ('berapa gaji magang?'
    bisa berskor lebih tinggi daripada pertanyaan sah), jadi kata kuncinya juga harus ada di potongan itu.
    """
    coverage = keyword_coverage(query, chunk)
    if coverage >= 0.99 and similarity >= 0.15:
        return MATCH_FOUND
    if coverage > 0.5 or (coverage == 0.5 and detect_category(query)):
        return MATCH_NEAR
    return MATCH_NONE


def is_curated(chunk: Dict[str, Any]) -> bool:
    """Potongan ringkasan yang disusun dari pedoman (bukan kutipan kata per kata)."""
    return str(chunk.get("id", "")).startswith("curated_")


def expand_query_tokens(tokens: List[str]) -> List[str]:
    expanded = list(tokens)
    for tok in tokens:
        if tok in SYNONYM_MAP:
            expanded.extend(SYNONYM_MAP[tok])
    return expanded


def cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    """
    Rumus Cosine Similarity sesuai Bab III Skripsi:
    Cosine Similarity(A, B) = (A . B) / (||A|| * ||B||)
    """
    norm_a = float(np.linalg.norm(vec_a))
    norm_b = float(np.linalg.norm(vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


def trim_excerpt(text: str) -> str:
    """Potongan sering mulai/berakhir di tengah kalimat: buang nomor halaman dan kata terpotong, beri elipsis."""
    text = re.sub(r"^\s*\d{1,3}\s+(?=[A-Z])", "", text).strip()
    if text and not (text[0].isupper() or text[0].isdigit() or text[0] in "(\"“•"):
        text = "… " + (text.split(" ", 1)[1] if " " in text else text)
    if text and text[-1] not in ".!?:;)”\"":
        text += " …"
    return text


def excerpt_around(query: str, text: str, size: int = 480) -> str:
    """Kutipan pendek di sekitar kata kunci pertama yang cocok, dipotong di batas kata."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= size:
        return trim_excerpt(text)
    low = text.lower()
    found = [low.find(w) for k in query_keywords(query) for w in (k, stem(k), *SYNONYM_MAP.get(k, []))]
    start = max(0, min((p for p in found if p >= 0), default=0) - 120)
    start = 0 if start == 0 else text.find(" ", start) + 1
    piece = text[start:start + size]
    if start + size < len(text):
        piece = piece.rsplit(" ", 1)[0] + " …"
    return f"… {piece}" if start else trim_excerpt(piece)


def format_plain_text_to_markdown(text: str) -> str:
    """Merapikan teks padat pedoman (1. ... 2. ... 3. ...) menjadi daftar Markdown rapi."""
    cleaned = re.sub(r"[ \t]+", " ", text).strip()
    # Pisahkan penomoran ' 1. ', ' 2. ', dst. menjadi baris baru
    cleaned = re.sub(r"(?<!\n)\s+(\d+\.\s+)", r"\n\1", cleaned)
    # Pisahkan label penting seperti 'Prosedur:', 'Tipe penulisan:', 'Form M-2:' menjadi sub-poin tebal
    for label in [
        "Tipe penulisan:", "Prosedur:", "Berkas Pendaftaran Sidang ke BAAK",
        "Pelaksanaan Sidang:", "Syarat Akademik:", "Form M-1:", "Form M-2:",
        "Form M-3:", "Form M-4:", "Form M-5:", "Form M-6:", "Form M-7:",
    ]:
        cleaned = cleaned.replace(f" {label}", f"\n\n**{label}**")
    cleaned = cleaned.replace(" -> ", " → ")
    return cleaned


LOCAL_MODE_NOTICE = (
    "> ℹ️ **Mode ringkas:** layanan AI sedang sibuk atau melebihi batas pemakaian, sehingga jawaban berikut "
    "berupa kutipan langsung dari pedoman tanpa perangkuman. Coba ajukan ulang beberapa menit lagi untuk jawaban lengkap.\n\n"
)


class RAGService:
    def __init__(self):
        self.chunks: List[Dict[str, Any]] = []
        self.vocab: Dict[str, int] = {}
        self.idf: np.ndarray = np.array([])
        self.doc_matrix: np.ndarray = np.array([])
        self.dense_matrix: Optional[np.ndarray] = None
        self._loaded = False
        self._dense_lock: Optional[asyncio.Lock] = None
        self._dense_failed_at: float = 0.0
        self.llm_breaker = CircuitBreaker(
            settings.LLM_BREAKER_FAILS, settings.LLM_BREAKER_COOLDOWN_S, settings.LLM_QUOTA_COOLDOWN_S)
        self.DENSE_RETRY_COOLDOWN_S = 600  # jika API embedding gagal, tunggu 10 menit sebelum mencoba lagi

    def load_knowledge_base(self, db: Optional[Session] = None) -> None:
        """Memuat chunk pedoman AKTIF dari database (lihat guideline_service untuk bootstrap/unggah)."""
        self.reload(db)

    def reload(self, db: Optional[Session] = None) -> None:
        self.apply_state(self.build_state(db))

    async def reload_async(self) -> None:
        """Bangun indeks di thread terpisah, lalu tukar referensi di event loop (atomik terhadap retrieve)."""
        state = await asyncio.to_thread(self.build_state)
        self.apply_state(state)

    def apply_state(self, state) -> None:
        self.chunks, self.vocab, self.idf, self.doc_matrix, self.dense_matrix = state
        self._dense_failed_at = 0.0
        self._loaded = True

    def build_state(self, db: Optional[Session] = None):
        """Membangun indeks dari tabel knowledge_chunks (is_active = true) tanpa mengubah state layanan."""
        own = db is None
        if own:
            from app.database import SessionLocal
            db = SessionLocal()
        try:
            rows = (
                db.query(KnowledgeChunk)
                .filter(KnowledgeChunk.is_active.is_(True))
                .order_by(KnowledgeChunk.id)
                .all()
            )
            chunks = [
                {
                    "id": r.chunk_uid,
                    "db_id": r.id,
                    "source_doc": r.source_doc,
                    "category": r.category,
                    "page": r.page_number,
                    "kind": chunk_kind(r.content),
                    "section": r.section_title or f"Halaman {r.page_number}",
                    "content": r.content,
                    "_emb": r.embedding_json,
                }
                for r in rows
            ]
        finally:
            if own:
                db.close()

        vocab, idf, doc_matrix = self._compute_tfidf(chunks)
        dense = self._dense_from_chunks(chunks)
        return chunks, vocab, idf, doc_matrix, dense

    @staticmethod
    def _dense_from_chunks(chunks: List[Dict[str, Any]]) -> Optional[np.ndarray]:
        if not chunks or any(not c.get("_emb") for c in chunks):
            return None
        try:
            mat = np.array([json.loads(c["_emb"]) for c in chunks], dtype=np.float64)
            if mat.ndim != 2:
                return None
        except Exception as exc:
            print(f"[RAG] Embedding di database tidak konsisten, memakai TF-IDF: {exc}")
            return None
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return mat / norms

    async def ensure_dense_embeddings(self) -> bool:
        return await self._ensure_dense_embeddings()

    async def _ensure_dense_embeddings(self) -> bool:
        """Melengkapi embedding (gemini-embedding-001) hanya untuk chunk yang belum punya, lalu menyimpannya di database."""
        if self.dense_matrix is not None and len(self.dense_matrix) == len(self.chunks):
            return True
        if not settings.GEMINI_API_KEY or not self.chunks:
            return False
        if time.time() - self._dense_failed_at < self.DENSE_RETRY_COOLDOWN_S:
            return False
        if self._dense_lock is None:
            self._dense_lock = asyncio.Lock()
        async with self._dense_lock:
            if self.dense_matrix is not None and len(self.dense_matrix) == len(self.chunks):
                return True
            return await self._build_dense_embeddings()

    async def _build_dense_embeddings(self) -> bool:
        chunks = self.chunks
        missing = [c for c in chunks if not c.get("_emb")]
        model_name = settings.GEMINI_EMBEDDING_MODEL
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:batchEmbedContents"
        headers = {"x-goog-api-key": settings.GEMINI_API_KEY, "Content-Type": "application/json"}
        batch_size = 80
        print(f"[RAG] Membangun {len(missing)} vektor embedding baru dengan {model_name}...")
        try:
            new_vectors: List[List[float]] = []
            async with httpx.AsyncClient(timeout=60.0) as client:
                for i in range(0, len(missing), batch_size):
                    batch = missing[i : i + batch_size]
                    reqs = [{
                        "model": f"models/{model_name}",
                        "content": {"parts": [{"text": f"{ch['source_doc']} - {ch.get('section', '')}\n{ch['content']}"}]},
                        "taskType": "RETRIEVAL_DOCUMENT",
                        "outputDimensionality": 768,
                    } for ch in batch]
                    resp = await client.post(url, json={"requests": reqs}, headers=headers)
                    resp.raise_for_status()
                    new_vectors.extend(e["values"] for e in resp.json()["embeddings"])
            if len(new_vectors) != len(missing):
                raise RuntimeError("Jumlah embedding dari API tidak sesuai.")
            await asyncio.to_thread(self._persist_embeddings, missing, new_vectors)
            for ch, vec in zip(missing, new_vectors):
                ch["_emb"] = json.dumps([round(float(x), 6) for x in vec])
            dense = self._dense_from_chunks(chunks)
            if dense is None:
                return False
            if chunks is self.chunks:  # tidak ada reload di tengah proses
                self.dense_matrix = dense
            return dense is not None
        except Exception as exc:
            self._dense_failed_at = time.time()
            print(f"[RAG] Gagal membangun Gemini Embedding, fallback ke TF-IDF: {exc}")
            return False

    async def _embed_query_gemini(self, query: str) -> Optional[np.ndarray]:
        """Embedding pertanyaan; None bila Gemini tidak dapat dihubungi (pencarian beralih ke TF-IDF lokal)."""
        if not settings.GEMINI_API_KEY:
            return None
        model_name = settings.GEMINI_EMBEDDING_MODEL
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:embedContent"
        headers = {"x-goog-api-key": settings.GEMINI_API_KEY, "Content-Type": "application/json"}
        payload = {
            "model": f"models/{model_name}",
            "content": {"parts": [{"text": query}]},
            "taskType": "RETRIEVAL_QUERY",
            "outputDimensionality": 768,
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                vec = np.array(resp.json()["embedding"]["values"], dtype=np.float64)
            norm = np.linalg.norm(vec)
            return vec / norm if norm > 0 else None
        except Exception as exc:
            print(f"[RAG] Gagal embed pertanyaan dengan Gemini, memakai TF-IDF: {exc}")
            return None

    @staticmethod
    def _persist_embeddings(chunks: List[Dict[str, Any]], vectors: List[List[float]]) -> None:
        from app.database import SessionLocal
        db = SessionLocal()
        try:
            by_id = {c["db_id"]: v for c, v in zip(chunks, vectors)}
            for row in db.query(KnowledgeChunk).filter(KnowledgeChunk.id.in_(list(by_id))).all():
                row.embedding_json = json.dumps([round(float(x), 6) for x in by_id[row.id]])
            db.commit()
        except Exception as exc:
            db.rollback()
            print(f"[RAG] Gagal menyimpan embedding ke database: {exc}")
        finally:
            db.close()

    @staticmethod
    def _compute_tfidf(chunks: List[Dict[str, Any]]) -> Tuple[Dict[str, int], np.ndarray, np.ndarray]:
        if not chunks:
            return {}, np.array([]), np.array([])
        tokenized_docs = []
        df = Counter()
        for ch in chunks:
            combined = f"{ch.get('section', '')} {ch.get('section', '')} {ch.get('source_doc', '')} {ch.get('content', '')}"
            toks = tokenize(combined)
            tokenized_docs.append(toks)
            for t in set(toks):
                df[t] += 1

        vocab = {term: idx for idx, term in enumerate(sorted(df.keys()))}
        num_docs = len(tokenized_docs)
        idf = np.zeros(len(vocab), dtype=np.float64)
        for term, idx in vocab.items():
            idf[idx] = math.log((1 + num_docs) / (1 + df[term])) + 1.0

        matrix = np.zeros((num_docs, len(vocab)), dtype=np.float64)
        for doc_idx, toks in enumerate(tokenized_docs):
            counts = Counter(toks)
            total = len(toks) or 1
            for term, cnt in counts.items():
                idx = vocab.get(term)
                if idx is not None:
                    matrix[doc_idx, idx] = ((1.0 + math.log(cnt)) / total) * idf[idx]
            norm = np.linalg.norm(matrix[doc_idx])
            if norm > 0:
                matrix[doc_idx] /= norm
        return vocab, idf, matrix

    def _vectorize_query_tfidf(self, query: str) -> np.ndarray:
        toks = expand_query_tokens(query_tokens(query))
        vec = np.zeros(len(self.vocab), dtype=np.float64)
        counts = Counter(toks)
        total = len(toks) or 1
        for term, cnt in counts.items():
            idx = self.vocab.get(term)
            if idx is not None:
                tf = 1.0 + math.log(cnt)
                vec[idx] = (tf / total) * self.idf[idx]
        return vec

    async def retrieve_async(
        self, query: str, topic_scope: str = "all", top_k: int = 4
    ) -> Tuple[List[Tuple[Dict[str, Any], float]], str]:
        if not self._loaded:
            self.load_knowledge_base()
        if not self.chunks:
            return [], "none"
        chunks_snapshot = self.chunks

        # 1. Prioritaskan Dense Semantic Embedding (Cosine Similarity murni ~0.75 - 0.92)
        if settings.GEMINI_API_KEY and await self._ensure_dense_embeddings():
            q_vec = await self._embed_query_gemini(query)
            dense = self.dense_matrix
            if q_vec is not None and dense is not None and len(dense) == len(chunks_snapshot):
                scored: List[Tuple[Dict[str, Any], float]] = []
                for idx, ch in enumerate(chunks_snapshot):
                    if topic_scope in ("magang", "skripsi") and ch.get("category") != topic_scope:
                        continue
                    if ch.get("kind") == "daftar_isi":
                        continue
                    sim = cosine_similarity(q_vec, dense[idx])
                    if sim > 0.35:
                        scored.append((ch, round(sim, 4)))
                scored.sort(key=lambda x: x[1], reverse=True)
                return scored[:top_k], "dense-embedding"

        # 2. Fallback: Sparse TF-IDF lokal
        return self.retrieve(query, topic_scope=topic_scope, top_k=top_k), "tfidf-local"

    def retrieve(
        self, query: str, topic_scope: str = "all", top_k: int = 4
    ) -> List[Tuple[Dict[str, Any], float]]:
        if not self._loaded:
            self.load_knowledge_base()
        if not self.chunks or len(self.vocab) == 0:
            return []

        q_vec = self._vectorize_query_tfidf(query)
        scored: List[Tuple[Dict[str, Any], float, float]] = []
        for idx, ch in enumerate(self.chunks):
            if topic_scope in ("magang", "skripsi") and ch.get("category") != topic_scope:
                continue
            if ch.get("kind", "isi") != "isi":  # daftar isi & formulir kosong bukan jawaban
                continue
            sim = cosine_similarity(q_vec, self.doc_matrix[idx])
            if is_curated(ch) and sim > 0.08:
                sim = min(0.99, sim * 1.35)
            if sim > 0.02:
                in_title = keyword_coverage(query, {"content": ch.get("section", "")})
                rank = sim * (0.35 + keyword_coverage(query, ch) + 0.5 * in_title)
                scored.append((ch, round(sim, 4), rank))

        scored.sort(key=lambda x: x[2], reverse=True)
        return [(ch, sim) for ch, sim, _ in scored[:top_k]]

    def active_sources(self) -> List[Dict[str, str]]:
        """Pedoman yang benar-benar dipakai chatbot saat ini (sesuai indeks aktif), urut kategori."""
        if not self._loaded:
            self.load_knowledge_base()
        seen = dict.fromkeys((c.get("category", ""), c["source_doc"]) for c in self.chunks)
        return [{"category": cat, "title": title} for cat, title in sorted(seen)]

    @staticmethod
    def build_retrieval_query(query: str, history: Optional[List[Dict[str, str]]]) -> str:
        """
        Pertanyaan lanjutan yang singkat (mis. 'kalau untuk magang?') tidak cukup untuk pencarian vektor.
        Gabungkan dengan pertanyaan pengguna sebelumnya agar konteks percakapan terbawa. Topik yang disebut di
        pertanyaan baru menggantikan topik lama, dan pertanyaan yang berdiri sendiri tidak digabung.
        """
        if not history or len(tokenize(query)) > 4:
            return query
        if not FOLLOW_UP_RE.search(query) and query_keywords(query):
            return query
        prev_user = [m["content"] for m in history if m.get("sender") == "user"]
        if not prev_user:
            return query
        # Lewati pertanyaan sebelumnya yang di luar topik bila ada yang jelas topiknya
        prev = next((q for q in reversed(prev_user) if detect_category(q)), prev_user[-1])[:300]
        new_cat, old_cat = detect_category(query), detect_category(prev)
        if new_cat and old_cat and new_cat != old_cat:
            prev = re.sub(rf"\b{old_cat}\b", "", prev, flags=re.I)
        new = re.sub(r"^\s*(kalau|kalo|bagaimana dengan|gimana dengan|terus|lalu|trus|dan)\s+", "", query, flags=re.I)
        return re.sub(r"\s+", " ", f"{prev.rstrip(' ?.!')} {new}").strip()

    @staticmethod
    def _history_category(history: Optional[List[Dict[str, str]]]) -> Optional[str]:
        """Topik (magang/skripsi) terakhir yang dibicarakan pengguna."""
        for m in reversed(history or []):
            cat = detect_category(m.get("content") or "") if m.get("sender") == "user" else None
            if cat:
                return cat
        return None

    def _not_found_answer(self) -> str:
        sources = self.active_sources()
        titles = [f"**{s['title']}**" for s in sources]
        if not titles:
            return ("Belum ada pedoman yang aktif, jadi pertanyaan Anda belum bisa dijawab. "
                    "Silakan hubungi **BAAK** atau ketua program studi Anda.")
        hints = {
            "magang": "- **Magang:** syarat SKS, formulir M-1 s.d. M-6, durasi, atau format laporan.\n",
            "skripsi": "- **Skripsi:** syarat proposal, bimbingan, margin/font/spasi, pendaftaran sidang, atau perpanjangan.\n",
        }
        cats = {s["category"] for s in sources}
        return (
            f"Maaf, saya tidak menemukan jawabannya di {' maupun '.join(titles)}.\n\n"
            "Coba sebutkan topiknya lebih spesifik, misalnya:\n"
            + "".join(text for cat, text in hints.items() if cat in cats) + "\n"
            "Untuk hal di luar pedoman, silakan tanyakan ke **BAAK** atau ketua program studi Anda."
        )

    @staticmethod
    def _unavailable_answer(category: str) -> str:
        return (
            f"**Pedoman {CATEGORY_LABEL[category]} sedang tidak tersedia**, jadi saya tidak bisa menjawab pertanyaan ini "
            "dengan rujukan resmi. Silakan tanyakan ke **BAAK** atau ketua program studi Anda."
        )

    @staticmethod
    def _citations(items: List[Tuple[Dict[str, Any], float]]) -> List[Dict[str, Any]]:
        """Daftar rujukan tanpa halaman ganda (skor tertinggi yang dipakai)."""
        out: Dict[Tuple[str, int, bool], Dict[str, Any]] = {}
        for ch, score in items:
            key = (ch["source_doc"], ch["page"], is_curated(ch))
            if key in out and out[key]["similarity"] >= score:
                continue
            out[key] = {
                "chunk_id": ch.get("db_id"),
                "source_doc": ch["source_doc"],
                "section": ch.get("section", f"Halaman {ch['page']}"),
                "page": ch["page"],
                "similarity": score,
                "category": ch.get("category", "all"),
                "summary": is_curated(ch),
            }
        return list(out.values())

    @staticmethod
    def _history_turns(history: Optional[List[Dict[str, str]]]) -> List[Tuple[str, str]]:
        """Riwayat terakhir sebagai [(peran 'user'|'assistant', teks)], maksimal 6 pesan, jawaban dipangkas."""
        turns: List[Tuple[str, str]] = []
        for m in (history or [])[-6:]:
            role = "user" if m.get("sender") == "user" else "assistant"
            text = (m.get("content") or "").strip()
            if not text:
                continue
            turns.append((role, text[:1500] if role == "user" else text[:700]))
        while turns and turns[0][0] != "user":  # percakapan LLM harus diawali giliran pengguna
            turns.pop(0)
        return turns

    async def answer(
        self, query: str, topic_scope: str = "all", history: Optional[List[Dict[str, str]]] = None
    ) -> Dict[str, Any]:
        start_time = time.perf_counter()
        retrieval_query = self.build_retrieval_query(query, history)
        asked_category = detect_category(retrieval_query)

        def reply(text: str, similarity: float = 0.0) -> Dict[str, Any]:
            return {
                "answer": text, "citations": [], "top_similarity": similarity, "provider": settings.LLM_PROVIDER,
                "response_time_ms": int((time.perf_counter() - start_time) * 1000),
            }

        # Pedoman untuk topik ini diarsipkan: katakan apa adanya, jangan menjawab dari pedoman kategori lain
        wanted = topic_scope if topic_scope in CATEGORY_LABEL else asked_category
        if wanted and self.chunks and not any(c.get("category") == wanted for c in self.chunks):
            return reply(self._unavailable_answer(wanted))

        scope = wanted or self._history_category(history) or "all"
        retrieved, retrieval_mode = await self.retrieve_async(retrieval_query, topic_scope=scope, top_k=4)
        dense = retrieval_mode == "dense-embedding"

        def weak(items) -> bool:
            if not items:
                return True
            if dense:
                return items[0][1] < 0.45
            return match_level(retrieval_query, *items[0]) == MATCH_NONE

        if weak(retrieved) and not wanted and scope != "all":  # topik percakapan ternyata tidak relevan
            retrieved, retrieval_mode = await self.retrieve_async(retrieval_query, topic_scope="all", top_k=4)
            dense = retrieval_mode == "dense-embedding"
        turns = self._history_turns(history)

        provider = (settings.LLM_PROVIDER or "local").lower()
        llm_configured = (
            (provider == "gemini" and bool(settings.GEMINI_API_KEY))
            or (provider == "openai" and bool(settings.OPENAI_API_KEY))
            or provider == "ollama"
        )
        # Dengan LLM, kecocokan kata diserahkan ke LLM; tanpa LLM, potongan yang tidak menjawab tidak ditampilkan
        if not retrieved or ((dense or not llm_configured) and weak(retrieved)):
            return reply(self._not_found_answer(), retrieved[0][1] if retrieved else 0.0)

        context_blocks = []
        citations = self._citations(retrieved)
        for rank, (ch, score) in enumerate(retrieved, start=1):
            context_blocks.append(
                f"[Sumber {rank}: {ch['source_doc']} | {ch.get('section', '')} | Hal. {ch['page']} | Cosine Similarity={score:.4f}]\n"
                f"{ch['content']}"
            )

        context_text = "\n\n".join(context_blocks)
        system_prompt = (
            "Anda adalah Asisten Cerdas Administrasi Magang dan Tugas Akhir (Skripsi) resmi "
            "Institut Bisnis dan Informatika Kwik Kian Gie (IBI KKG).\n\n"
            "ATURAN WAJIB:\n"
            "1. ANTI-HALUSINASI: Jawab HANYA berdasarkan KONTEKS PEDOMAN RESMI yang diberikan. "
            "Jika detail tertentu tidak tercantum, katakan jujur dan sarankan konfirmasi ke BAAK/Kaprodi.\n"
            "2. FORMAT SANGAT RAPI (Markdown): Selalu susun jawaban yang enak dibaca:\n"
            "   - Mulai langsung dengan 1 kalimat ringkas yang menyebut rujukan pedoman & halamannya.\n"
            "   - Gunakan subjudul (`###`) bila ada beberapa bagian (misalnya Persyaratan, Tipe Penulisan, dan Alur Prosedur).\n"
            "   - Gunakan daftar bernomor (`1.`, `2.`, `3.`) untuk urutan langkah atau syarat, dan *bullet points* (`-`) untuk rincian.\n"
            "   - Cetak **tebal** pada angka/kata kunci penting (misal **128 SKS**, **IPK minimal 2,00**, **Map Hijau**, **Form M-5**).\n"
            "   - Jangan pernah menulis semua poin menumpuk dalam satu paragraf panjang."
        )
        user_prompt = f"KONTEKS PEDOMAN RESMI IBI KKG:\n{context_text}\n\nPERTANYAAN MAHASISWA:\n{query}"

        llm_answer: Optional[str] = None
        degraded = False
        if llm_configured and self.llm_breaker.is_open():
            degraded = True  # kuota/gangguan terdeteksi: lewati LLM sementara agar jawaban cepat
        elif llm_configured:
            try:
                if provider == "gemini":
                    llm_answer = await self._call_gemini(system_prompt, user_prompt, turns)
                elif provider == "openai":
                    llm_answer = await self._call_openai(system_prompt, user_prompt, turns)
                else:
                    llm_answer = await self._call_ollama(system_prompt, user_prompt, turns)
                if llm_answer:
                    self.llm_breaker.record_success()
            except LLMUnavailable as exc:
                _, status, retry_after = (list(exc.args) + [None, None])[:3]
                self.llm_breaker.record_failure(quota=(status == 429), retry_after_s=retry_after)
                print(f"[RAG] LLM tidak tersedia ({provider}): {exc.args[0]}")
            except Exception as exc:
                self.llm_breaker.record_failure()
                print(f"[RAG] Error memanggil LLM ({provider}): {exc}")

        if not llm_answer:
            degraded = degraded or llm_configured
            llm_answer, used = self._build_local_rag_response(
                retrieval_query, retrieved, dense=dense, follow_up=retrieval_query != query,
                other_topic=bool(asked_category and topic_scope in CATEGORY_LABEL and asked_category != topic_scope))
            citations = self._citations(used)
            if degraded:
                llm_answer = LOCAL_MODE_NOTICE + llm_answer
            provider = "local-rag"

        elapsed_ms = int((time.perf_counter() - start_time) * 1000)
        return {
            "answer": llm_answer,
            "citations": citations,
            "top_similarity": retrieved[0][1],
            "response_time_ms": elapsed_ms,
            "provider": provider,
        }

    async def _call_gemini(self, system_prompt: str, user_prompt: str, turns: Optional[List[Tuple[str, str]]] = None) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
        headers = {
            "x-goog-api-key": settings.GEMINI_API_KEY,
            "Content-Type": "application/json",
        }
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {"role": "user" if r == "user" else "model", "parts": [{"text": t}]} for r, t in (turns or [])
            ] + [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1200},
        }
        last_exc: Optional[Exception] = None
        async with httpx.AsyncClient(timeout=30.0) as client:
            for attempt in range(settings.LLM_MAX_RETRIES + 1):
                retry_after: Optional[float] = None
                try:
                    resp = await client.post(url, json=payload, headers=headers)
                    if resp.status_code in RETRYABLE_STATUS:
                        retry_after = retry_after_seconds(resp)
                        last_exc = httpx.HTTPStatusError(
                            f"HTTP {resp.status_code}", request=resp.request, response=resp)
                        if resp.status_code == 429 and (retry_after is None or retry_after > 8):
                            break  # kuota habis: menunggu di dalam request tidak akan membantu
                    else:
                        resp.raise_for_status()
                        data = resp.json()
                        parts = data["candidates"][0]["content"].get("parts", [])
                        # Model Gemini 3.x dapat mengembalikan beberapa part (mis. thought signature); gabungkan teksnya
                        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                        return text.strip()
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_exc = exc
                if attempt < settings.LLM_MAX_RETRIES:
                    await asyncio.sleep(backoff_delay(attempt, settings.LLM_RETRY_BASE_S, retry_after))
        status = getattr(getattr(last_exc, "response", None), "status_code", None)
        resp_obj = getattr(last_exc, "response", None)
        raise LLMUnavailable(
            f"Gemini tidak tersedia ({status or type(last_exc).__name__})",
            status, retry_after_seconds(resp_obj) if resp_obj is not None else None,
        )

    async def _call_openai(self, system_prompt: str, user_prompt: str, turns: Optional[List[Tuple[str, str]]] = None) -> str:
        url = f"{settings.OPENAI_BASE_URL.rstrip('/')}/chat/completions"
        headers = {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}
        payload = {
            "model": settings.OPENAI_MODEL,
            "temperature": 0.2,
            "messages": [{"role": "system", "content": system_prompt}]
            + [{"role": r, "content": t} for r, t in (turns or [])]
            + [{"role": "user", "content": user_prompt}],
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"].strip()

    async def _call_ollama(self, system_prompt: str, user_prompt: str, turns: Optional[List[Tuple[str, str]]] = None) -> str:
        url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
        payload = {
            "model": settings.OLLAMA_MODEL,
            "stream": False,
            "messages": [{"role": "system", "content": system_prompt}]
            + [{"role": r, "content": t} for r, t in (turns or [])]
            + [{"role": "user", "content": user_prompt}],
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["message"]["content"].strip()

    def _build_local_rag_response(
        self, query: str, retrieved: List[Tuple[Dict[str, Any], float]], *,
        dense: bool = False, follow_up: bool = False, other_topic: bool = False,
    ) -> Tuple[str, List[Tuple[Dict[str, Any], float]]]:
        """Jawaban tanpa LLM berupa kutipan pedoman, beserta potongan yang benar-benar dipakai."""
        usable = [(ch, sc) for ch, sc in retrieved if ch.get("kind", "isi") == "isi"] or retrieved
        primary_chunk, primary_score = usable[0]
        level = match_level(query, primary_chunk, primary_score)
        if level == MATCH_NONE and not dense:
            return self._not_found_answer(), []

        lines = []
        if follow_up:
            lines.append(f"*Dipahami sebagai: {query}*\n")
        if level != MATCH_FOUND or other_topic:
            why = ("Filter pedoman Anda berbeda dengan topik pertanyaan ini." if other_topic
                   else "Saya tidak menemukan jawaban yang pasti di pedoman.")
            lines.append(f"> **Belum tentu menjawab.** {why} Ini bagian yang paling mendekati; "
                         "pastikan ke BAAK atau ketua program studi Anda.\n")
        section = primary_chunk.get("section") or ""
        place = f"Hal. {primary_chunk['page']}" if not section or section.startswith("Halaman") \
            else f"*{section}*, Hal. {primary_chunk['page']}"
        lines.append(f"Dari **{primary_chunk['source_doc']}** ({place}):\n")
        if level == MATCH_FOUND:
            lines.append(format_plain_text_to_markdown(trim_excerpt(primary_chunk["content"])))
        else:
            lines.append(excerpt_around(query, primary_chunk["content"]))

        used = [(primary_chunk, primary_score)]
        extras = [
            (ch, sc) for ch, sc in usable[1:3]
            if sc >= max(0.15, primary_score * 0.65) and (dense or match_level(query, ch, sc) != MATCH_NONE)
        ]
        if extras and level == MATCH_FOUND:
            used += extras
            lines.append("\n### Bagian lain yang terkait")
            for ch, sc in extras:
                snippet = re.sub(r"\s+", " ", trim_excerpt(ch["content"])).strip()
                if len(snippet) > 360:
                    snippet = snippet[:360].rsplit(" ", 1)[0] + " …"
                lines.append(f"- **{ch['source_doc']} (Hal. {ch['page']}):** {snippet}")
        return "\n".join(lines), used


rag_service = RAGService()
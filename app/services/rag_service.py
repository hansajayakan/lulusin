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
}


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
        toks = expand_query_tokens(tokenize(query))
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
        q_lower = query.lower()

        auto_boost_cat = None
        if topic_scope == "all":
            if any(w in q_lower for w in ["magang", "m-1", "m1", "m-2", "m2", "m-5", "m5", "m-6", "m6", "supervisor", "160 jam"]):
                auto_boost_cat = "magang"
            elif any(w in q_lower for w in ["skripsi", "sidang", "proposal", "plagiasi", "spps", "poster", "naskah ringkas", "128 sks"]):
                auto_boost_cat = "skripsi"

        scored: List[Tuple[Dict[str, Any], float]] = []
        for idx, ch in enumerate(self.chunks):
            if topic_scope in ("magang", "skripsi") and ch.get("category") != topic_scope:
                continue
            sim = cosine_similarity(q_vec, self.doc_matrix[idx])
            if str(ch.get("id", "")).startswith("curated_") and sim > 0.08:
                sim = min(0.99, sim * 1.35)
            if auto_boost_cat and ch.get("category") == auto_boost_cat and sim > 0.05:
                sim = min(0.99, sim * 1.15)
            if sim > 0.02:
                scored.append((ch, round(sim, 4)))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]

    @staticmethod
    def build_retrieval_query(query: str, history: Optional[List[Dict[str, str]]]) -> str:
        """
        Pertanyaan lanjutan yang singkat (mis. 'kalau untuk magang?') tidak cukup untuk pencarian vektor.
        Gabungkan dengan pertanyaan pengguna sebelumnya agar konteks percakapan terbawa.
        """
        if not history or len(tokenize(query)) > 4:
            return query
        prev_user = [m["content"] for m in history if m.get("sender") == "user"]
        if not prev_user:
            return query
        return f"{prev_user[-1][:300]} {query}"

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
        retrieved, retrieval_mode = await self.retrieve_async(retrieval_query, topic_scope=topic_scope, top_k=4)
        turns = self._history_turns(history)

        min_threshold = 0.45 if retrieval_mode == "dense-embedding" else 0.08
        if not retrieved or retrieved[0][1] < min_threshold:
            elapsed_ms = int((time.perf_counter() - start_time) * 1000)
            return {
                "answer": (
                    "Maaf, informasi yang Anda tanyakan tidak ditemukan secara spesifik di dalam "
                    "**Buku Pedoman Magang SI-TI 2023/2024** maupun **Buku Pedoman Skripsi TI 2023/2024** "
                    "IBI Kwik Kian Gie.\n\n"
                    "Silakan perjelas pertanyaan Anda seputar:\n"
                    "- **SOP Magang:** syarat SKS, formulir M-1 s.d. M-6, durasi minimal 160 jam, atau format laporan.\n"
                    "- **SOP Skripsi:** syarat pengajuan proposal, bimbingan, format margin/font/spasi, pendaftaran sidang, atau perpanjangan (SPPS).\n\n"
                    "Jika pertanyaan bersifat kasus khusus, silakan konfirmasi langsung ke **BAAK** atau **Ketua Program Studi Teknik Informatika**."
                ),
                "citations": [],
                "top_similarity": retrieved[0][1] if retrieved else 0.0,
                "response_time_ms": elapsed_ms,
                "provider": settings.LLM_PROVIDER,
            }

        context_blocks = []
        citations = []
        for rank, (ch, score) in enumerate(retrieved, start=1):
            context_blocks.append(
                f"[Sumber {rank}: {ch['source_doc']} | {ch.get('section', '')} | Hal. {ch['page']} | Cosine Similarity={score:.4f}]\n"
                f"{ch['content']}"
            )
            citations.append({
                "source_doc": ch["source_doc"],
                "section": ch.get("section", f"Halaman {ch['page']}"),
                "page": ch["page"],
                "similarity": score,
                "category": ch.get("category", "all"),
            })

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

        provider = (settings.LLM_PROVIDER or "local").lower()
        llm_answer: Optional[str] = None

        llm_configured = (
            (provider == "gemini" and bool(settings.GEMINI_API_KEY))
            or (provider == "openai" and bool(settings.OPENAI_API_KEY))
            or provider == "ollama"
        )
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
            llm_answer = self._build_local_rag_response(retrieval_query, retrieved)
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
        self, query: str, retrieved: List[Tuple[Dict[str, Any], float]]
    ) -> str:
        primary_chunk, primary_score = retrieved[0]
        body = format_plain_text_to_markdown(primary_chunk["content"])
        lines = [
            f"Berdasarkan **{primary_chunk['source_doc']}** (*{primary_chunk.get('section', '')}*, Hal. {primary_chunk['page']}), berikut ketentuan resminya:\n",
            body,
        ]
        extras = [
            (ch, sc) for ch, sc in retrieved[1:3]
            if sc >= max(0.15, primary_score * 0.65)
        ]
        if extras:
            lines.append("\n### Informasi Pendukung Terkait")
            for ch, sc in extras:
                snippet = re.sub(r"\s+", " ", ch["content"]).strip()
                if len(snippet) > 360:
                    snippet = snippet[:360].rsplit(" ", 1)[0] + "..."
                lines.append(f"- **{ch['source_doc']} (Hal. {ch['page']}):** {snippet}")
        return "\n".join(lines)


rag_service = RAGService()
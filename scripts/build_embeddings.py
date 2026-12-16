import json
import sys
import time
from pathlib import Path
import httpx
import numpy as np

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.config import settings


def main():
    api_key = settings.GEMINI_API_KEY
    if not api_key:
        print("ERROR: GEMINI_API_KEY di file .env masih kosong!")
        return

    model_name = getattr(settings, "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    chunks_path = ROOT_DIR / "knowledge_base" / "pedoman_chunks.json"
    cache_path = ROOT_DIR / "knowledge_base" / "pedoman_embeddings.json"

    with open(chunks_path, "r", encoding="utf-8") as f:
        chunks = json.load(f)

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:batchEmbedContents"
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }

    batch_size = 20  # Ukuran kecil agar aman dari limit TPM tier gratis
    all_vectors = []
    total_batches = (len(chunks) + batch_size - 1) // batch_size

    print(f"Membuat embedding untuk {len(chunks)} chunks menggunakan {model_name} ({total_batches} batch)...")

    with httpx.Client(timeout=60.0) as client:
        for b_idx in range(total_batches):
            start = b_idx * batch_size
            batch = chunks[start : start + batch_size]
            reqs = [
                {
                    "model": f"models/{model_name}",
                    "content": {
                        "parts": [
                            {"text": f"{ch['source_doc']} - {ch.get('section', '')}\n{ch['content']}"}
                        ]
                    },
                    "taskType": "RETRIEVAL_DOCUMENT",
                    "outputDimensionality": 768,
                }
                for ch in batch
            ]

            for attempt in range(1, 6):
                resp = client.post(url, json={"requests": reqs}, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    for emb in data["embeddings"]:
                        all_vectors.append(emb["values"])
                    print(f"  [OK] Batch {b_idx + 1}/{total_batches} selesai ({len(all_vectors)}/{len(chunks)} chunks)")
                    break
                elif resp.status_code == 429:
                    wait_sec = 30
                    print(f"  [429 Rate Limit] Batch {b_idx + 1} menunggu {wait_sec} detik (percobaan {attempt}/5)...")
                    time.sleep(wait_sec)
                else:
                    print(f"  [ERROR HTTP {resp.status_code}] {resp.text}")
                    return
            else:
                print("Gagal karena terus terkena rate limit. Coba jalankan ulang beberapa menit lagi.")
                return

            # Jeda ringan antar-batch agar stabil di tier gratis
            if b_idx < total_batches - 1:
                time.sleep(2.5)

        mat = np.array(all_vectors, dtype=np.float64)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        mat = mat / norms

        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump({"model": model_name, "vectors": mat.tolist()}, f)
        print(f"\nSUKSES! Cache embedding tersimpan di: {cache_path}")

        # Uji langsung Cosine Similarity untuk pertanyaan Anda
        test_q = "Apa saja syarat pengajuan proposal skripsi Prodi Teknik Informatika?"
        q_url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:embedContent"
        q_resp = client.post(
            q_url,
            headers=headers,
            json={
                "model": f"models/{model_name}",
                "content": {"parts": [{"text": test_q}]},
                "taskType": "RETRIEVAL_QUERY",
                "outputDimensionality": 768,
            },
        )
        if q_resp.status_code == 200:
            q_vec = np.array(q_resp.json()["embedding"]["values"], dtype=np.float64)
            q_vec = q_vec / (np.linalg.norm(q_vec) or 1.0)
            sims = mat @ q_vec
            top_idx = np.argsort(sims)[::-1][:3]
            print(f"\nHasil Uji Cosine Similarity ({model_name}):")
            print(f"Pertanyaan: {test_q}")
            for rank, idx in enumerate(top_idx, start=1):
                ch = chunks[idx]
                print(f"  Top-{rank}: {sims[idx]*100:.2f}% | {ch['source_doc']} Hal. {ch['page']} ({ch.get('section', '')})")


if __name__ == "__main__":
    main()
# Lulusin — Asisten Magang & Skripsi IBI Kwik Kian Gie

**Judul Skripsi:**  
*Implementasi Sistem Cerdas Berbasis Web Menggunakan Chatbot RAG dan Automatic Document Quality Checker untuk Pendukung Administrasi Magang dan Tugas Akhir Kampus*  
**Penulis:** Hans Pramudya (NIM: 51230144) — Program Studi Teknik Informatika, Institut Bisnis dan Informatika Kwik Kian Gie

---

## Arsitektur & Teknologi (Sesuai Bab I–III Skripsi)
- **Backend:** Python 3.10+ & **FastAPI** (asynchronous, Pydantic validation)
- **Frontend:** **HTMX 2.0** (partial DOM update tanpa full page reload) + **Tailwind CSS** + Jinja2
- **Database:** **PostgreSQL 16** (`SQLAlchemy 2.0`, skema DDL tersedia di `database/schema.sql`; mendukung fallback SQLite untuk pengujian cepat lokal)
- **Autentikasi Kampus:** Sesi login disimpan di server (tabel `user_sessions`, bisa dicabut kapan saja) dengan HTTP-Only Signed Cookie + validasi domain kampus **`kwikkiangie.ac.id` beserta seluruh subdomainnya** (mis. `@student.kwikkiangie.ac.id`), pembatasan percobaan login (anti *brute force*), dan kata sandi minimal 8 karakter (huruf + angka)
- **Modul 1 — Chatbot RAG:** Basis pengetahuan dari *Pedoman Magang SI-TI 2023/2024* & *Pedoman Skripsi TI 2023/2024* (196 chunks siap pakai), pencarian vektor **Cosine Similarity**, dan integrasi opsional LLM (**Google Gemini / OpenAI / Ollama**) dengan *fallback* RAG lokal anti-halusinasi.
- **Modul 2 — Automatic Document Quality Checker:** Parsing XML berkas `.docx` dengan **`python-docx`** (konversi Twips/EMU ke cm dengan toleransi `±0,05 cm`), pengecekan ukuran kertas A4, margin (3 / 2,5 / 2,5 / 2,5 cm), jenis & ukuran font, spasi baris, serta **Rule-Based NLP** (deteksi typo/kata tidak baku KBBI & validasi cetak miring *italic* istilah asing). Kata serapan resmi KBBI (mis. *supervisor*, *server*, *token*) dikenali melalui leksikon ±74 ribu lema KBBI (`data/kbbi_lemma.txt`) sehingga tidak dituntut italic.

- **Panel Admin (`/admin`):** dashboard ringkasan, **Manajemen Pedoman** (unggah PDF baru, arsipkan/aktifkan/hapus), **Manajemen Akun & Sesi** (daftar akun mahasiswa/dosen/staf, ubah peran, nonaktifkan, cabut sesi login, hapus akun lulusan satu per satu atau massal), serta **Jejak Audit** seluruh tindakan Admin.
- **Chatbot** membawa riwayat percakapan sesi (6 pesan terakhir) ke LLM dan ke proses pencarian, sehingga pertanyaan lanjutan seperti "kalau untuk skripsi?" tetap dipahami.
- **Aset frontend lokal:** CSS Tailwind hasil build (`app/static/css/tailwind.css`) dan htmx/marked/DOMPurify (`app/static/vendor/`) disajikan dari server sendiri, tanpa CDN.

---

## Peran & Admin Pertama
Peran: `mahasiswa`, `dosen`, `staf` (dipilih saat registrasi) dan `admin` (hanya dapat diberikan oleh Admin).
Admin pertama dibuat dengan salah satu cara berikut:
- Isi `ADMIN_EMAIL` di `.env` (jika akunnya sudah terdaftar, otomatis dijadikan Admin saat server start; jika belum, isi juga `ADMIN_PASSWORD`).
- Atau jalankan: `python scripts/create_admin.py email@kwikkiangie.ac.id` (di Docker: `docker compose exec web python scripts/create_admin.py email@kwikkiangie.ac.id`).

Catatan: `ADMIN_EMAIL` bersifat *bootstrap* dan diterapkan setiap server start (berguna sebagai jalan darurat bila Admin terkunci). Kosongkan setelah tidak diperlukan.

---

## Cara Menjalankan Aplikasi

### Opsi A — Menjalankan Lokal (Python + Virtual Environment)
1. Ekstrak folder proyek ini dan masuk ke direktorinya:
   ```bash
   cd simta_ai_ibikkg
   ```
2. Buat virtual environment & instal dependensi:
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS / Linux:
   source venv/bin/activate

   pip install -r requirements.txt
   ```
3. Salin `.env.example` menjadi `.env` lalu sesuaikan konfigurasi database:
   ```bash
   cp .env.example .env
   ```
   - **Menggunakan PostgreSQL (Direkomendasikan sesuai Bab II–III):**  
     Buat database `simta_ai_db` di PostgreSQL, jalankan `database/schema.sql`, lalu isi `DATABASE_URL` di `.env`:
     ```env
     DATABASE_URL="postgresql+psycopg2://simta_user:simta_pass@localhost:5432/simta_ai_db"
     ```
   - **Pengujian Cepat Lokal (Tanpa instalasi PostgreSQL dulu):**  
     Aktifkan baris `DATABASE_URL="sqlite:///./simta_ai_dev.db"` di `.env`.
4. *(Opsional)* Mengaktifkan LLM pada Chatbot RAG:
   - Secara default `LLM_PROVIDER="local"` sehingga Chatbot RAG **langsung jalan tanpa API Key** menggunakan Cosine Similarity + ekstraksi pedoman resmi.
   - Untuk jawaban generatif penuh menggunakan **Google Gemini**, isi di `.env`:
     ```env
     LLM_PROVIDER="gemini"
     GEMINI_API_KEY="AIzaSy..."
     GEMINI_MODEL="gemini-3.5-flash-lite"
     ```
5. Jalankan server FastAPI:
   ```bash
   uvicorn app.main:app --reload
   ```
6. Buka browser di: **http://127.0.0.1:8000**

### Opsi B — Menjalankan dengan Docker Compose (PostgreSQL 16 + pgvector + FastAPI)
```bash
cp .env.example .env
docker compose up --build
```
Aplikasi otomatis berjalan di **http://localhost:8000** terhubung langsung ke PostgreSQL 16.

> Nama infrastruktur Docker (`simta_ai_postgres`, `simta_ai_web`, database `simta_ai_db`, folder `simta_ai_ibikkg`) sengaja
> **tidak diganti** setelah aplikasi bernama Lulusin, agar volume database lama tetap terpakai dan data tidak hilang.
> Nama "Lulusin" hanya mengubah tampilan/branding. Folder `knowledge_base/` di-*mount* ke container, sehingga PDF pedoman
> yang diunggah Admin (`knowledge_base/uploads/`) tersimpan di komputer Anda dan ikut perlu di-backup.

---

## Akun Demo & Validasi Email Kampus
Sistem hanya menerima login dan registrasi menggunakan email kampus **`@kwikkiangie.ac.id` atau subdomainnya** (contoh: `@student.kwikkiangie.ac.id`, `@staff.kwikkiangie.ac.id`). Domain tiruan seperti `@fakekwikkiangie.ac.id` atau `@kwikkiangie.ac.id.evil.com` tetap ditolak.

> **Sudah punya database PostgreSQL dari versi lama?** Lihat `PANDUAN_UPGRADE_V3.md`. Perubahan skema dari versi 3
> diterapkan otomatis saat server start (`app/migrations.py`); berkas SQL setara ada di `database/migrations/`
> (`001` untuk email subdomain, `002` untuk fitur Admin).

Akun demo **mati secara default**. Untuk keperluan demo, isi di `.env` lalu jalankan ulang server:
```env
SEED_DEMO_USER=true
DEMO_USER_PASSWORD="kata-sandi-khusus-demo"
```
Akun fiktif `demo@kwikkiangie.ac.id` (peran Mahasiswa) akan dibuat dan kredensialnya tampil di halaman login.
Kembalikan ke `false` dan jalankan ulang server untuk menonaktifkannya.

Mengganti kata sandi akun Admin: `python scripts/create_admin.py email@kwikkiangie.ac.id --reset-password`

Coba masukkan email di luar domain kampus (misal `hans@gmail.com`) saat login atau registrasi untuk memverifikasi pengujian Black-Box penolakan akses non-kampus.

---

## Pengujian Otomatis
```bash
pip install pytest
python -m pytest -q tests
```
Mencakup validasi email kampus + subdomain, alur registrasi/login, chatbot, document checker (kata serapan KBBI, istilah asing, typo, halaman lanskap, sel tabel gabungan), ekspor CSV, dan proteksi keamanan.

## Checklist Sebelum Deploy (Produksi)
- Isi `SECRET_KEY` acak (≥ 32 karakter), set `COOKIE_SECURE=true` (HTTPS) dan `SEED_DEMO_USER=false`.
- Jangan pernah membagikan file `.env` (berisi API key). Jika `.env` sempat ikut terbagikan, buat ulang API key di Google AI Studio.
- Ganti Tailwind Play CDN (`cdn.tailwindcss.com`) dengan file CSS hasil build Tailwind CLI agar lebih cepat dan stabil.

## Script Pendukung Pengujian Bab IV
1. **Membuat contoh dokumen `.docx` (Valid & Invalid) untuk uji Document Checker:**
   ```bash
   python scripts/generate_sample_docx.py
   ```
2. **Menghitung Precision, Recall, F1-Score, Accuracy & SUS:**
   ```bash
   python scripts/evaluate_confusion_matrix.py
   ```
3. **Memperbarui Knowledge Base jika ada PDF Pedoman edisi baru:** gunakan menu **Admin → Manajemen Pedoman**
   (unggah PDF, arsipkan edisi lama). Skrip `scripts/ingest_pdfs.py` dan `scripts/build_embeddings.py` bersifat *legacy*
   (hanya membangun `pedoman_chunks.json` awal; setelah instalasi pertama database menjadi sumber kebenaran).

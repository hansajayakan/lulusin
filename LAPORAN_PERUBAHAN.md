# Laporan Perubahan & Audit Website (versi 2)

Semua perubahan sudah diuji otomatis: **42 tes lulus** (`python -m pytest -q tests`).

## 1. Bug utama yang diperbaiki

### a. "Supervisor" dianggap wajib italic (Document Checker)
- **Penyebab:** deteksi istilah asing hanya mencocokkan `data/foreign_terms.txt` (975 kata) dengan daftar kata umum KBBI yang kecil (2.268 kata). Kata serapan resmi seperti *supervisor*, *server*, *token*, *folder*, *input* ada di daftar istilah asing tetapi tidak ada di daftar KBBI kecil, sehingga dianggap kata asing.
- **Perbaikan:** ditambahkan leksikon **74.536 lema/sublema KBBI** (`data/kbbi_lemma.txt`, diambil dari daftar entri aplikasi KBBI resmi). Kata yang tercatat di KBBI kini **tidak** dituntut italic dan **tidak** dianggap typo.
- **Pengecualian homograf** (`FOREIGN_DESPITE_KBBI`): *email* tetap ditandai karena di KBBI artinya "enamel" (padanan bakunya *surel/pos-el*).
- **Frasa asing tetap utuh:** kata serapan di dalam frasa Inggris tetap ikut ditandai, mis. *Asynchronous **Server** Gateway Interface*, ***Main** Success Path*.
- **Kamus tidak baku diperbaiki:** `moril`, `materiil`, dan `mencolok` sebenarnya **baku** menurut KBBI, tetapi sebelumnya ditandai salah. Ketiganya dihapus dari `kbbi_nonstandard.json`. Ditambahkan `survey → survei`.

### b. Email @student.kwikkiangie.ac.id ditolak (Login/Registrasi)
- Validasi sekarang menerima `@kwikkiangie.ac.id` **dan semua subdomainnya** (`@student.`, `@staff.`, dll.).
- Domain tiruan tetap ditolak: `@fakekwikkiangie.ac.id`, `@kwikkiangie.ac.id.evil.com`.
- Pengecekan sesi (`auth.py`) memakai aturan yang sama. Sebelumnya, akun subdomain akan langsung "ter-logout" meski berhasil daftar.
- `database/schema.sql`: constraint `LIKE '%@kwikkiangie.ac.id'` diganti regex yang menerima subdomain. Untuk database PostgreSQL lama, jalankan `database/migrations/001_izinkan_subdomain_email.sql`.
- Teks di halaman login/registrasi dan pesan galat diperbarui (contoh: `nim@student.kwikkiangie.ac.id`).

## 2. Bug & anomali lain yang diperbaiki
| Area | Masalah | Perbaikan |
|---|---|---|
| Checker | Halaman **lanskap** A4 (untuk tabel lebar) dianggap salah ukuran kertas | Kertas A4 lanskap diterima; margin jilid 3 cm boleh di atas/bawah |
| Checker | Sel tabel yang di-*merge* menghasilkan temuan ganda | Tiap sel hanya diperiksa sekali |
| Checker | Parsing berjalan di *event loop* sehingga server macet saat file besar diproses | Dijalankan di *threadpool* |
| Checker | Riwayat di panel kiri tidak bertambah setelah pemindaian | Diperbarui otomatis (HTMX OOB) |
| Checker | Tombol bisa diklik berulang saat proses | Tombol dinonaktifkan selama proses |
| Chatbot | Filter pedoman kembali ke "Semua" setiap kali kirim pesan (`form.reset()`) | Hanya kolom pesan yang dikosongkan; filter mengikuti sesi |
| Chatbot | Sesi baru tidak muncul di sidebar sebelum halaman di-*reload* | Sidebar diperbarui otomatis |
| Chatbot | Tombol hapus sesi tak terlihat di HP (hanya muncul saat *hover*) | Selalu terlihat di layar kecil |
| Chatbot | Pesan gagal kirim hilang tanpa info | Muncul pesan galat; teks tetap di kolom input |
| Chatbot | `topic_scope` & panjang pesan tidak divalidasi (bisa galat 500 di PostgreSQL) | Divalidasi (maks. 2.000 karakter) |
| Chatbot | `?session_id=` milik orang lain/tidak ada menampilkan halaman kosong | Diarahkan ke /chatbot |
| RAG | Jika API embedding gagal, setiap pertanyaan mencoba ulang membangun 196 embedding (lambat) | Jeda 10 menit sebelum mencoba lagi + *lock* agar tidak ganda |
| RAG | Tabel `knowledge_chunks` tidak ikut diperbarui setelah `ingest_pdfs.py` (hanya diisi saat kosong) | Disinkronkan otomatis saat server start |
| RAG | Kolom `embedding_json` tidak pernah diisi (padahal Bab III menyebut "basis data vektor") | Vektor embedding kini disimpan ke kolom tersebut |
| RAG | Respons Gemini 3.x bisa berisi beberapa *part* | Seluruh teks digabung |
| Auth | Pesan validasi tampil dalam bahasa Inggris ("String should have at least…") | Diterjemahkan ke bahasa Indonesia |
| Auth | Request HTMX tanpa sesi menyisipkan halaman login ke dalam area chat/hasil | Diarahkan penuh ke /login |
| Auth | Akun nonaktif bisa "login" lalu terpental tanpa pesan | Ditolak dengan pesan jelas |
| Auth | Program studi bisa diisi bebas lewat request manual | Divalidasi terhadap daftar prodi |
| Auth | Pendaftaran ganda bersamaan menyebabkan galat 500 | Ditangani dengan pesan "sudah terdaftar" |

## 3. Keamanan
- **Anti brute force:** login dikunci 15 menit setelah 5 kali gagal (per IP + email).
- **Kata sandi:** minimal 8 karakter dan wajib mengandung huruf serta angka (sebelumnya 6 karakter bebas).
- **XSS:** pesan galat parsing dokumen kini di-*escape*.
- **CSV/Formula Injection:** sel CSV yang diawali `= + - @` dinetralkan; ditambah BOM UTF-8 agar rapi di Excel.
- **Upload:** dibaca bertahap (tidak memuat file raksasa ke memori), dicek benar-benar ZIP .docx, ada proteksi *zip bomb*, dan nama file dibersihkan.
- **Header keamanan:** `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `Cache-Control: no-store` untuk halaman pribadi.
- **Konfigurasi produksi baru di `.env`:** `COOKIE_SECURE`, `SEED_DEMO_USER` (akun demo & kredensialnya bisa disembunyikan), `LOGIN_MAX_ATTEMPTS`, `LOGIN_LOCK_MINUTES`. Server menampilkan peringatan jika `SECRET_KEY` masih bawaan.
- `/health` tidak lagi membocorkan konfigurasi domain.
- Ditambah `.gitignore` dan `.dockerignore` agar `.env`, `venv/`, dan database lokal tidak ikut ter-*commit* atau masuk ke image Docker.

## 4. Hal yang perlu Anda lakukan
1. **API key Gemini:** file `.env` asli Anda (berisi API key) ikut masuk di zip lama. Jika zip itu pernah dibagikan ke orang lain, buat ulang key di Google AI Studio. `.env` **tidak** disertakan di zip baru, jadi salin `.env` lama Anda ke folder baru.
2. Jika memakai PostgreSQL dari Docker/`schema.sql` lama, jalankan migrasi `001_izinkan_subdomain_email.sql`.
3. Folder `venv/` (149 MB, khusus Windows) tidak disertakan. Buat ulang dengan `python -m venv venv` lalu `pip install -r requirements.txt`.
4. Sampel `contoh_skripsi_INVALID_uji.docx` dibuat ulang: kata "testing" (ternyata tercatat di KBBI) diganti "debugging" agar tetap menjadi kasus uji istilah asing. Jika Bab IV memakai angka *confusion matrix* dari sampel lama, hitung ulang.

## 5. Kesesuaian dengan draf Bab I–IV (perlu disesuaikan di naskah)
- **Use Case Login (Bab IV):** ubah "@kwikkiangie.ac.id" menjadi "domain kwikkiangie.ac.id beserta subdomainnya (mis. @student.kwikkiangie.ac.id)". Ada sekitar 10 kemunculan di naskah. Tambahkan juga *exception path* baru: akun dikunci sementara setelah 5 kali gagal login.
- **Rule-Based NLP (Bab III/IV):** sebutkan bahwa sistem memakai leksikon lema KBBI untuk mengenali kata serapan resmi, sehingga kata seperti *supervisor* tidak wajib dicetak miring.
- **Basis data vektor (Bab III hlm. metodologi & Waterfall):** implementasi menyimpan vektor di kolom `knowledge_chunks.embedding_json` (PostgreSQL) dan cache JSON, tanpa ekstensi pgvector. Sesuaikan kalimatnya atau sebutkan pgvector sebagai pengembangan lanjutan.
- **Chatbot (Bab IV):** jika `GEMINI_API_KEY` kosong, pencarian memakai TF-IDF + Cosine Similarity lokal (bukan *dense embedding*). Ini sudah tercakup di *alternate path*, tetapi sebaiknya disebut eksplisit.
- **Typo pada naskah** (hasil pindaian website terhadap draf Anda): *terorganisir → terorganisasi* (2×), *mensimulasikan → menyimulasikan*, *non-fungsional → nonfungsional*. Kata *Praktek* muncul di judul referensi, jadi biarkan sesuai sumber aslinya.
- Bagian Bab IV "Rancangan Antarmuka", "Sistem yang Dihasilkan", "Hasil Pengujian", serta "Analisis dan Pembahasan" masih kosong di draf. Tes otomatis di `tests/` bisa dijadikan dasar tabel Black-Box Testing.

## 6. Saran pengembangan lanjutan (opsional, belum dikerjakan)
- Ganti Tailwind Play CDN dengan CSS hasil build (Tailwind CLI) untuk produksi.
- Chatbot belum membawa riwayat percakapan ke LLM (tiap pertanyaan berdiri sendiri).
- Logout bersifat *stateless* (cookie bertanda tangan). Sesi lama tetap valid hingga 12 jam jika cookie dicuri; bisa ditambah tabel sesi server.

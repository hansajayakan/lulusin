# Laporan Perubahan Lulusin v3

Verifikasi: **64 tes otomatis lulus** di SQLite dan di PostgreSQL 16 (`python -m pytest -q tests`; untuk PostgreSQL set `TEST_DATABASE_URL`).
Migrasi diuji di PostgreSQL 16 asli dari database versi 2 yang berisi data, lewat empat jalur: naik versi otomatis, start ulang (idempoten), instalasi baru dari `schema.sql`, dan migrasi SQL manual. Tampilan dicek di browser (Chrome headless) tanpa galat konsol.

## Soal scope
Fitur Admin masih sejalan dengan skripsi: pedoman yang bisa diganti edisinya adalah basis pengetahuan Chatbot (Bab I tujuan 2 dan Use Case "Perbarui Basis Pengetahuan PDF" di Bab IV, yang sebelumnya hanya bisa lewat skrip di server). Manajemen akun sengaja dibuat ringkas sebagai fitur pendukung, bukan fokus penelitian.

## 1. Nama: Lulusin
Nama tampilan, judul halaman, logo, README, dan judul API diganti. **Nama infrastruktur Docker tidak diganti** (`simta_ai_postgres`, `simta_ai_web`, database `simta_ai_db`, folder `simta_ai_ibikkg`) agar volume database lama tetap terpakai dan data tidak hilang. Kata "SIMTA" yang merujuk pada sistem kampus tetap dipertahankan. `APP_NAME="SIMTA AI ..."` di `.env` lama otomatis dibaca sebagai "Lulusin".

## 2. Role Admin dan dashboard khusus (`/admin`)
- Peran: `mahasiswa`, `dosen`, `staf` (dipilih saat registrasi; bukan hak istimewa) dan `admin`. Admin tidak bisa dipilih saat registrasi, hanya diberikan oleh Admin lain, lewat `ADMIN_EMAIL` di `.env`, atau `scripts/create_admin.py`.
- Seluruh `/admin/*` memberi 403 untuk non-Admin dan mengarahkan ke login untuk yang belum masuk.
- Halaman: Ringkasan (jumlah akun per peran, sesi aktif, dokumen dipindai, pertanyaan chatbot, status basis pengetahuan, peringatan bila satu kategori tidak punya pedoman aktif), Manajemen Pedoman, Akun Pengguna, Sesi Aktif, Jejak Audit.
- **Jejak audit:** setiap unggah/arsip/hapus pedoman, ubah peran, nonaktifkan/hapus akun, dan cabut sesi dicatat (siapa, kapan, apa, IP).

## 3. Manajemen Pedoman
- Admin mengunggah PDF (kategori magang/skripsi, judul, versi). Sistem memvalidasi (header PDF, ukuran maks. 30 MB, maks. 500 halaman, tidak terenkripsi, ada lapisan teks), memotong teks per halaman, menyimpannya ke database, dan **langsung aktif di Chatbot** tanpa restart (embedding dihitung untuk potongan baru saja bila Gemini aktif).
- **Arsipkan** (tidak dipakai Chatbot, bisa **diaktifkan kembali**) dan **hapus permanen** (hanya untuk yang sudah diarsipkan; potongan teks dan berkas PDF ikut terhapus).
- Dua pedoman 2023/2024 yang sudah ada otomatis menjadi pedoman "bawaan" yang juga bisa diarsipkan. Basis pengetahuan kini bersumber dari database (bukan JSON), sehingga aman terhadap restart.
- **Batas yang perlu Anda ketahui:** unggahan pedoman memperbarui pengetahuan **Chatbot**. Standar pemeriksa dokumen (A4, margin 3/2,5/2,5/2,5, font 12 pt, spasi 2) tetap dari konfigurasi sistem (`app/config.py`), bukan dibaca dari PDF. Jika pedoman edisi baru mengubah angka-angka itu, ubah di konfigurasi. Bila ingin angka tersebut bisa diatur Admin lewat dashboard, itu pengembangan terpisah.

## 4. Manajemen Akun dan Sesi
- Daftar akun dengan pencarian (nama, email, NIM; mis. "5123" untuk satu angkatan), filter peran/status, dan paginasi.
- Ubah peran, nonaktifkan/aktifkan, **cabut semua sesi** satu akun, hapus akun (beserta seluruh riwayat chat dan pemeriksaan), dan **hapus massal akun mahasiswa** (pilih beberapa lalu satu tombol).
- Menonaktifkan akun langsung mencabut sesinya: perangkat yang sedang login terputus pada permintaan berikutnya.
- Pengaman: tidak bisa menonaktifkan/menghapus/mengubah peran akun sendiri, akun Admin tidak bisa dihapus (turunkan perannya dulu), hapus massal hanya untuk Mahasiswa, Admin aktif terakhir tidak bisa dinonaktifkan.
- Halaman **Sesi Aktif** menampilkan seluruh sesi (IP, perangkat, aktivitas terakhir) dan bisa dicabut satu per satu.

## 5. Saran peningkatan sebelumnya (dari laporan v2, bagian 6)
| Saran | Status |
|---|---|
| Sesi sisi server (logout stateless, sesi lama tetap valid 12 jam) | **Selesai.** Sesi disimpan di tabel `user_sessions`; logout, nonaktifkan akun, dan Admin benar-benar mencabutnya. Cookie curian setelah logout terbukti tidak berlaku (tes `test_logout_mencabut_sesi_di_server`). |
| Chatbot belum membawa riwayat percakapan | **Selesai.** 6 pesan terakhir dikirim ke Gemini/OpenAI/Ollama, dan pertanyaan lanjutan yang singkat digabung dengan pertanyaan sebelumnya untuk pencarian vektor. |
| Ganti Tailwind Play CDN dengan CSS hasil build | **Selesai.** `app/static/css/tailwind.css` (hasil build, ikut di zip, tanpa perlu Node untuk menjalankan). htmx, marked, dan DOMPurify juga disajikan lokal sehingga tidak bergantung CDN. |
Tambahan keamanan: pemeriksaan `Origin` pada POST/DELETE (anti-CSRF lintas situs), redirect Admin hanya ke path internal, sesi kedaluwarsa dibersihkan otomatis.

## 6. Database dan migrasi
- Tabel baru: `guideline_documents`, `user_sessions`, `admin_audit_logs`; kolom baru `knowledge_chunks.guideline_id` dan `is_active`.
- Diterapkan **otomatis saat server start** (`app/migrations.py`, idempoten). `schema.sql` (instalasi baru) dan `database/migrations/002_admin_dan_pedoman.sql` (manual, opsional) setara.
- Embedding Gemini yang sudah ada dipindahkan ke database sehingga tidak perlu dibangun ulang.

## 7. Catatan untuk naskah (Bab III/IV)
- Tambah **Use Case Admin**: kelola pedoman, kelola akun & sesi, lihat jejak audit; ubah Use Case "Perbarui Basis Pengetahuan PDF" (Aktor Admin) dari skrip server menjadi unggah lewat dashboard.
- **ERD:** tambahkan tabel `guideline_documents`, `user_sessions`, `admin_audit_logs`, serta kolom baru `knowledge_chunks` dan peran pada `users`. Use Case Login/Logout: sesi disimpan di server, dan akun nonaktif ditolak.
- Rule-Based NLP, kata serapan KBBI, subdomain email: lihat `LAPORAN_PERUBAHAN.md` bagian 5.
- Judul dan nama sistem di naskah: gunakan "Lulusin" bila ingin konsisten dengan aplikasinya.

## 8. Belum dikerjakan
- Pemeriksa dokumen masih memakai satu set standar format (belum per-pedoman atau per-angkatan).
- Belum ada notifikasi email maupun fitur lupa/reset kata sandi.
- Upload PDF yang hanya berisi gambar (hasil scan) ditolak; belum ada OCR.

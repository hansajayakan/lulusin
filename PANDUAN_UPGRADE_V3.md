# Panduan Upgrade ke Lulusin v3 (Docker, data tetap aman)

Untuk Anda yang sudah menjalankan versi 2 dengan `docker compose` (PowerShell, Windows). **Tidak ada perintah SQL manual**:
perubahan database (tabel & kolom baru, pedoman bawaan) diterapkan otomatis saat server start dan sudah diuji pada
PostgreSQL 16 yang berisi data versi 2 (akun, riwayat chat, hasil pemeriksaan, 196 potongan pedoman + embedding tetap utuh).

## 1. Backup dulu (2 menit)
```powershell
cd simta_ai_ibikkg
docker exec simta_ai_postgres pg_dump -U simta_user -d simta_ai_db -f /tmp/backup_v2.sql
docker cp simta_ai_postgres:/tmp/backup_v2.sql ..\backup_v2.sql
Copy-Item -Recurse knowledge_base ..\backup_knowledge_base
cd ..
```

## 2. Hentikan container lama (JANGAN pakai `-v`)
```powershell
cd simta_ai_ibikkg
docker compose down
cd ..
```

## 3. Pasang kode baru, nama folder tetap `simta_ai_ibikkg`
Folder di dalam zip bernama `simta_ai_ibikkg` agar volume database lama tetap terpakai.
```powershell
Rename-Item simta_ai_ibikkg simta_ai_ibikkg_lama
Expand-Archive lulusin_v3.zip -DestinationPath .
Copy-Item simta_ai_ibikkg_lama\.env simta_ai_ibikkg\.env
Copy-Item -Recurse -Force simta_ai_ibikkg_lama\knowledge_base\* simta_ai_ibikkg\knowledge_base\
```

## 4. Ubah `.env` (buka `simta_ai_ibikkg\.env`)
Biarkan semua isi lama (terutama `SECRET_KEY`, `GEMINI_API_KEY`). Tambahkan/ubah:
```env
APP_NAME="Lulusin"
ADMIN_EMAIL="email-anda@kwikkiangie.ac.id"
```
Akun dengan email di `ADMIN_EMAIL` otomatis dijadikan **Admin** saat server start (kata sandinya tidak berubah).
Opsional untuk server produksi: `COOKIE_SECURE=true` (bila HTTPS) dan `SEED_DEMO_USER=false`.

## 5. Jalankan versi baru
```powershell
cd simta_ai_ibikkg
docker compose up -d --build
docker compose logs web --tail 30
```
Log yang benar memuat tiga baris ini (hanya pada start pertama):
```
[Migrasi] Skema diperbarui: knowledge_chunks.guideline_id, knowledge_chunks.is_active
[Pedoman] 2 pedoman bawaan dibentuk dari 196 chunk.
[Admin] Akun email-anda@kwikkiangie.ac.id dijadikan Admin.
```

## 6. Pastikan data lama masih ada
```powershell
docker exec simta_ai_postgres psql -U simta_user -d simta_ai_db -c "SELECT (SELECT COUNT(*) FROM users) AS akun, (SELECT COUNT(*) FROM chat_messages) AS pesan_chat, (SELECT COUNT(*) FROM document_checks) AS cek_dokumen, (SELECT COUNT(*) FROM knowledge_chunks) AS potongan_pedoman, (SELECT COUNT(*) FROM guideline_documents) AS pedoman;"
docker exec simta_ai_postgres psql -U simta_user -d simta_ai_db -c "SELECT email, role FROM users ORDER BY id;"
```
Angka akun, pesan_chat, cek_dokumen, dan potongan_pedoman harus **sama dengan sebelum upgrade**; `pedoman` bernilai 2.
Lalu buka http://localhost:8000, login, dan pastikan menu **Admin** muncul.

> Semua pengguna perlu **login ulang satu kali** karena mekanisme sesi berganti (sesi kini disimpan di server dan bisa dicabut Admin).

## Kembali ke versi lama bila perlu
```powershell
cd simta_ai_ibikkg
docker compose down
cd ..
Remove-Item -Recurse -Force simta_ai_ibikkg
Rename-Item simta_ai_ibikkg_lama simta_ai_ibikkg
cd simta_ai_ibikkg
docker compose up -d --build
```
Database versi 3 hanya menambah tabel/kolom, jadi versi lama tetap bisa membacanya (sudah diuji: login, chat, dan dashboard v2 berjalan
di atas database v3). Satu catatan: PDF pedoman yang sempat diunggah Admin di v3 tidak dikenal versi lama dan akan terabaikan.
Bila tetap bermasalah, pulihkan dari `backup_v2.sql`
(`DROP SCHEMA public CASCADE; CREATE SCHEMA public;` lalu `psql -f backup_v2.sql`, lihat panduan sebelumnya).

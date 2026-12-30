# Build CSS (opsional)

Berkas `app/static/css/tailwind.css` sudah disertakan, jadi **tidak perlu Node.js untuk menjalankan aplikasi**.
Bila Anda mengubah kelas Tailwind di `app/templates/**/*.html`, bangun ulang CSS-nya:

```bash
cd frontend
npm install
npm run build:css
```

Pustaka JavaScript (htmx, marked, DOMPurify, docx-preview, JSZip) disimpan lokal di `app/static/vendor/` sehingga aplikasi tidak
bergantung pada CDN eksternal.

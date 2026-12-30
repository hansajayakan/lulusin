# Sumber data kamus

- `kbbi_lemma.txt` — 74.536 lema/sublema satu kata dari daftar entri mentah KBBI
  (diekstrak dari basis data aplikasi KBBI resmi; repositori publik
  `damzaky/kumpulan-kata-bahasa-indonesia-KBBI`, berkas `list_1.0.0.txt`).
  Dipakai Document Checker untuk mengenali kata serapan resmi (mis. *supervisor*,
  *server*, *token*) agar tidak dituntut cetak miring dan tidak dianggap typo.
- `kbbi_common_words.txt` — kata umum KBBI untuk saran perbaikan typo.
- `kbbi_nonstandard.json` — pasangan kata tidak baku → baku.
- `foreign_terms.txt` — kamus istilah asing. Istilah yang juga ada di KBBI otomatis
  dianggap serapan, kecuali yang tercantum di `FOREIGN_DESPITE_KBBI`
  (`app/services/doc_checker_service.py`), misalnya *email* (di KBBI berarti enamel).
- `english_words.txt` — sekitar 60 ribu kata Inggris umum dari SCOWL ukuran 10–50 (paket npm `wordlist-english`
  1.2.1, izin di `LICENSE_SCOWL.txt`), sudah dikurangi lema KBBI dan kata umum Indonesia. Jangan disunting;
  istilah baru cukup ditambahkan ke `foreign_terms.txt`.
- `english_name_words.txt` — kata Inggris yang juga nama orang (mis. *Brown*, *Grace*). Bila berhuruf awal
  kapital, kata ini hanya ditandai kalau berdampingan dengan istilah asing lain.
- `product_names.txt` — nama produk yang memuat kata asing umum (mis. Visual Studio Code).
  Tidak dituntut cetak miring karena pedoman mengecualikan nama.

Untuk menambah pengecualian, cukup edit berkas teks di atas (satu kata per baris).

/*
 * Naskah lengkap: menggambar berkas Word di browser dan menandai letak setiap temuan.
 *
 * Berkas dibaca dari komputer pengguna dan tidak dikirim lagi ke server. Server hanya memberi petunjuk
 * (urutan paragraf, kata, dan margin yang salah). Urutan paragraf dihitung sama dengan doc_checker_service.py:
 * semua <w:p> di dalam <w:body> sesuai urutan dokumen.
 */
(() => {
    const PUSTAKA = ['/static/vendor/jszip-3.10.2.min.js', '/static/vendor/docx-preview-0.4.1.min.js'];
    const { awal: AWAL, akhir: AKHIR } = window.gambarWord.TANDA;
    const LEBAR_A4 = 794;  // piksel CSS
    const GAYA = `
        :host { all: initial; display: block; }
        .naskah { width: max-content; min-width: 100%; box-sizing: border-box; padding: 14px; }
        section.docx { --k: calc(var(--besar, 1) * var(--susut, 1)); transform: scale(var(--k)); transform-origin: 0 0;
            margin: 0 calc(var(--w, 0px) * (var(--k) - 1)) calc(var(--t, 0px) * (var(--k) - 1) + 18px) max(0px, (100% - var(--w, 0px) * var(--k)) / 2); background: #fff; box-shadow: 0 1px 2px rgba(11,31,58,.18), 0 14px 30px -14px rgba(11,31,58,.4); }
        .docx { hyphens: manual; text-rendering: geometricPrecision; font-kerning: none; font-variant-ligatures: none; }
        section.docx > article { width: 100%; }
        .docx p.lanjutan::before { content: none !important; }
        .docx p[style*="--gantung"]::before { display: inline-block; min-width: var(--gantung); text-indent: 0; }
        b-tab { display: inline-block; overflow: hidden; height: 1px; box-sizing: border-box; text-indent: 0; white-space: pre; }
        b-tab.titik { height: .16em; background: radial-gradient(circle at 50% 50%, currentColor .055em, transparent .075em) right center / .25em 100% repeat-x; print-color-adjust: exact; -webkit-print-color-adjust: exact; } b-tab.garisan { border-bottom: 1px solid currentColor; }
        .docx p { position: relative; }
        .docx p.rumus { text-align: center; } .rumus math { math-style: normal; font-size: 1em; } .rumus ms { font-style: italic; }
        .docx p[data-n] { cursor: pointer; }
        .docx p[data-n]::after { content: ""; position: absolute; left: -12px; top: 0; bottom: 0; width: 4px; background: #b91c1c; }
        .docx p.pilih { background: rgba(251,191,36,.38); }
        mark { background: none; color: inherit; }
        mark[data-n] { background: rgba(185,28,28,.1); text-decoration: underline wavy #b91c1c 1.5px; text-underline-offset: 3px; cursor: pointer; }
        mark[data-n].pilih { background: #fbbf24; }
        .selisih { position: absolute; z-index: 2; background: rgba(185,28,28,.16); cursor: pointer; }
        .selisih.pilih { background: rgba(251,191,36,.5); }
        .left, .right { top: 0; bottom: 0; } .top, .bottom { left: 0; right: 0; }
        .garis { position: absolute; z-index: 2; border: 0 solid #b91c1c; pointer-events: none; }
        .garis.std { border-style: dashed; }
        .garis.left { border-left-width: 1.5px; } .garis.right { border-right-width: 1.5px; }
        .garis.top { border-top-width: 1.5px; } .garis.bottom { border-bottom-width: 1.5px; }
        .ukur { position: absolute; z-index: 3; padding: 1px 4px; background: rgba(255,255,255,.9); color: #b91c1c; font: 650 17px/1.25 "Schibsted Grotesk", sans-serif; text-align: center; pointer-events: none; }
        .ukur.left, .ukur.right { top: 12cm; bottom: auto; }
        .ukur.left { left: 4px; } .ukur.right { right: 4px; }
        .ukur.top, .ukur.bottom { left: 50%; right: auto; transform: translateX(-50%); white-space: nowrap; }
        .ukur.top { top: 4px; } .ukur.bottom { bottom: 4px; }
        .batas-a4 { position: absolute; z-index: 2; left: 0; top: 0; box-sizing: border-box; border: dashed #b91c1c; border-width: 0 2px 2px 0; pointer-events: none; }
        .batas-a4.pilih { border-width: 0 6px 6px 0; }`;

    // --- Berkas yang dipilih harus sama dengan yang diperiksa ---
    let tabelCrc = null;
    function crc32(bytes) {
        tabelCrc ||= Uint32Array.from({ length: 256 }, (_, n) => {
            for (let k = 0; k < 8; k++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
            return n >>> 0;
        });
        let c = 0xffffffff;
        for (let i = 0; i < bytes.length; i++) c = tabelCrc[(c ^ bytes[i]) & 255] ^ (c >>> 8);
        return (c ^ 0xffffffff) >>> 0;
    }
    async function bacaBilaSama(file, sidik) {
        if (!file || file.size !== sidik.size) return null;
        const bytes = new Uint8Array(await file.arrayBuffer());
        return crc32(bytes) === sidik.crc ? bytes : null;
    }

    let pustaka = null;
    function muatPustaka() {
        pustaka ||= PUSTAKA.reduce((rantai, src) => rantai.then(() => new Promise((ok, gagal) => {
            const s = document.createElement('script');
            s.src = src; s.onload = ok; s.onerror = () => gagal(new Error(`Gagal memuat ${src}`));
            document.head.append(s);
        })), Promise.resolve()).catch((e) => { pustaka = null; throw e; });
        return pustaka;
    }

    // Dokumen bisa berasal dari orang lain: tautan dimatikan dan tidak ada elemen aktif yang boleh ikut
    function bersihkan(isi) {
        isi.querySelectorAll('script, iframe, object, embed, link, base, meta, form').forEach((e) => e.remove());
        isi.querySelectorAll('*').forEach((e) => {
            for (const a of [...e.attributes]) {
                if (/^on/i.test(a.name) || (/href$/i.test(a.name) && !/^(blob:|data:image\/)/i.test(a.value))) e.removeAttribute(a.name);
            }
        });
    }

    // --- Menandai temuan ---
    function bagianParagraf(isi, semuaP, n) {
        const awal = isi.querySelector(`[id="${AWAL}${n}"]`)?.closest('p');
        const akhir = isi.querySelector(`[id="${AKHIR}${n}"]`)?.closest('p');
        if (!awal) return [];
        if (!akhir || akhir === awal) return [awal];
        return semuaP.slice(semuaP.indexOf(awal), semuaP.indexOf(akhir) + 1);
    }
    function tandaiKata(paragraf, tanda) {
        const kata = tanda.word.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[\\s/-]+');
        const pola = new RegExp(`(?<![\\p{L}\\p{N}_])${kata}(?![\\p{L}\\p{N}_])`, 'giu');
        const simpul = [];
        let teks = '';
        paragraf.forEach((p) => {
            for (const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT); w.nextNode();) {
                simpul.push([w.currentNode, teks.length]);
                teks += w.currentNode.data;
            }
        });
        let ada = 0;
        for (const m of [...teks.matchAll(pola)].reverse()) {
            const awal = m.index, akhir = awal + m[0].length;
            const kena = simpul.filter(([s, di]) => di < akhir && di + s.length > awal);
            // Yang sudah miring bukan kesalahan
            if (tanda.italic && kena.every(([s]) => /italic|oblique/.test(getComputedStyle(s.parentElement).fontStyle))) continue;
            kena.reverse().forEach(([s, di]) => {
                const r = document.createRange();
                r.setStart(s, Math.max(0, awal - di));
                r.setEnd(s, Math.min(s.length, akhir - di));
                const mark = document.createElement('mark');
                mark.dataset.n = tanda.n;
                mark.dataset.p = tanda.p;
                r.surroundContents(mark);
            });
            ada++;
            // Simpul terpotong, tetapi yang di sebelah kiri tetap sah karena dikerjakan dari belakang
        }
        return ada;
    }
    const cm = (v) => `${String(v).replace('.', ',')} cm`;
    function tandaiMargin(halaman, bagian) {
        const el = (kelas, gaya, n) => {
            const d = document.createElement('div');
            d.className = kelas;
            Object.assign(d.style, gaya);
            if (n) d.dataset.n = n;
            halaman.append(d);
            return d;
        };
        bagian.wrong.forEach((w) => {
            const ukuran = ['left', 'right'].includes(w.side) ? 'width' : 'height';
            if (w.std !== null) {
                el(`selisih ${w.side}`, { [w.side]: `${w.from}cm`, [ukuran]: `${w.size}cm` }, w.n);
                el(`garis std ${w.side}`, { [w.side]: `${w.std_at}cm` });
            }
            el(`garis ${w.side}`, { [w.side]: `${w.at}cm` });
            const label = el(`ukur ${w.side}`, {});
            const salah = document.createElement('del');
            salah.textContent = cm(w.actual);
            label.append(salah);
            if (w.std !== null) label.append(ukuran === 'width' ? document.createElement('br') : ' ', cm(w.std));
        });
        if (bagian.paper_n) el('batas-a4', { width: `${bagian.a4[0]}cm`, height: `${bagian.a4[1]}cm`, maxHeight: '100%' }, bagian.paper_n);
    }
    function tandai(isi, data, { halaman, bagian }) {
        const semuaP = [...isi.querySelectorAll('article p')];
        const perParagraf = new Map();
        data.marks.forEach((m) => perParagraf.set(m.p, [...(perParagraf.get(m.p) || []), m]));
        perParagraf.forEach((daftar, n) => {
            const paragraf = bagianParagraf(isi, semuaP, n);
            if (!paragraf.length) return;
            const utuh = daftar.filter((m) => !m.word || !tandaiKata(paragraf, m)).map((m) => m.n);
            paragraf.forEach((p) => { p.dataset.p = n; if (utuh.length) p.dataset.n = utuh.join(' '); });
        });
        halaman.forEach((h, i) => { if (data.sections[bagian[i]]) tandaiMargin(h, data.sections[bagian[i]]); });
        isi.querySelectorAll('[id]').forEach((e) => e.removeAttribute('id'));
    }

    // --- Panel di halaman hasil ---
    function siapkan(area, pilihBaris) {
        const panel = area.querySelector('[data-naskah]');
        if (!panel || panel.dataset.siap) return;
        panel.dataset.siap = '1';
        const data = JSON.parse(panel.dataset.naskah);
        const cari = (s) => panel.querySelector(s);
        const gulir = cari('.gulir-naskah'), status = cari('.status-naskah'), pilih = cari('.pilih-berkas');
        const meja = panel.closest('.meja');
        let akar = null, besar = 1, pas = 1;

        let lebarUmum = LEBAR_A4;
        function samakanLebar() {
            // Lampiran lanskap dikecilkan selebar halaman lain, supaya tidak mendorong semuanya keluar layar
            const halaman = [...akar.querySelectorAll('section.docx')];
            const lebar = halaman.map((s) => parseFloat(s.style.width) * 96 / 72 || LEBAR_A4);
            lebarUmum = [...lebar].sort((a, b) => a - b)[lebar.length >> 1] || LEBAR_A4;
            // Naskah diperkecil dengan transform, bukan zoom, supaya baris tidak dihitung ulang dan tetap di tempatnya
            const kotak = halaman.map((s) => [s.offsetWidth, s.offsetHeight]);
            halaman.forEach((s, i) => {
                s.style.setProperty('--susut', Math.min(1, lebarUmum / lebar[i]));
                s.style.setProperty('--w', `${kotak[i][0]}px`);
                s.style.setProperty('--t', `${kotak[i][1]}px`);
            });
        }
        function ukur(baru) {
            const tengah = (gulir.scrollTop + gulir.clientHeight / 2) / besar;
            besar = Math.min(2, Math.max(.3, baru));
            akar.querySelector('.naskah').style.setProperty('--besar', besar);
            gulir.scrollTop = tengah * besar - gulir.clientHeight / 2;
        }
        const hitungPas = () => { pas = Math.min(1, (gulir.clientWidth - 30) / lebarUmum); };
        function ke(el) {
            // Di HP satu halaman utuh terlalu kecil untuk dibaca, jadi diperbesar saat menunjuk satu temuan
            if (besar < .6) ukur(.8);
            const a = el.getBoundingClientRect(), b = gulir.getBoundingClientRect();
            const tinggi = Math.min(a.height, gulir.clientHeight * .5);
            const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
            const lebar = Math.min(a.width, gulir.clientWidth * .8);
            gulir.scrollTo({
                top: gulir.scrollTop + a.top - b.top - (gulir.clientHeight - tinggi) / 2,
                left: gulir.scrollLeft + a.left - b.left - (gulir.clientWidth - lebar) / 2,
                behavior: calm || Math.abs(a.top - b.top) > 4000 ? 'auto' : 'smooth',
            });
        }
        area.pilihNaskah = (n, paragraf) => {
            if (!akar) return;
            akar.querySelectorAll('.pilih').forEach((e) => e.classList.remove('pilih'));
            const semua = [...akar.querySelectorAll(`[data-n~="${n}"]`)];
            const satu = paragraf === undefined ? semua : semua.filter((e) => e.dataset.p === String(paragraf));
            semua.forEach((e) => e.classList.add('pilih'));
            if (satu[0]) ke(satu[0]);
        };

        // Tanda hanya terlihat selama catatannya ada di daftar: nama yang diabaikan hilang, dan kembali saat dibatalkan
        area.segarkanTanda = () => {
            if (!akar || !panel.isConnected) return;
            const baris = [...area.querySelectorAll('[data-row]')];
            const ada = new Set(baris.map((r) => r.dataset.row));
            akar.querySelectorAll('[data-semua]').forEach((e) => {
                const n = e.dataset.semua.split(' ').filter((x) => ada.has(x)).join(' ');
                if (n) e.dataset.n = n;
                else { delete e.dataset.n; e.classList.remove('pilih'); }
            });
            baris.forEach((r) => r.classList.toggle('ada-gambar', Boolean(akar.querySelector(`[data-n~="${r.dataset.row}"]`))));
        };

        async function tampilkan(bytes) {
            status.textContent = 'Menampilkan naskah lengkap…';
            try {
                await muatPustaka();
                const { isi, gaya, adaCatatan, rapikan } = await window.gambarWord(bytes, new Set(data.marks.map((m) => m.p)));
                bersihkan(isi);
                const wadah = document.createElement('div');
                gulir.replaceChildren(wadah);
                akar = wadah.attachShadow({ mode: 'open' });
                const milikKita = document.createElement('style');
                milikKita.textContent = GAYA;
                akar.append(gaya, milikKita, isi);
                panel.classList.add('tampil');
                meja.classList.add('penuh');
                pilih.hidden = true;
                // Huruf harus sudah siap sebelum letak baris diukur; browser baru memuatnya bila diminta
                await Promise.all(['', 'bold ', 'italic ', 'italic bold '].map((v) => document.fonts.load(`${v}16px "Times New Roman"`))
                    .concat(document.fonts.load('16px "Arial MT"'))).catch(() => {});
                await document.fonts.ready;
                // Pengatur zoom bisa sudah berjalan saat panel muncul; penataan harus pada skala 1
                isi.style.setProperty('--besar', 1);
                tandai(isi, data, rapikan());
                samakanLebar();
                hitungPas();
                ukur(pas);
                gulir.scrollTop = 0;
                akar.querySelectorAll('[data-n]').forEach((e) => { e.dataset.semua = e.dataset.n; });
                area.segarkanTanda();
                const memanjang = [...akar.querySelectorAll('section.docx')].some((s) => {
                    const kotak = s.getBoundingClientRect();
                    return kotak.height > kotak.width * 1.8;
                });
                cari('.catatan-halaman').textContent = !adaCatatan && memanjang
                    ? 'Berkas ini tidak menyimpan batas halaman, jadi beberapa halaman tampil sebagai satu lembar panjang.'
                    : 'Batas halaman bisa sedikit berbeda dengan di Word.';
                status.textContent = '';
                akar.addEventListener('click', (e) => {
                    const tanda = e.target.closest('[data-n]');
                    if (tanda) pilihBaris(tanda.dataset.n.split(' ')[0], tanda.dataset.p);
                });
            } catch (e) {
                console.warn('[naskah]', e);
                akar = null;
                panel.classList.remove('tampil');
                meja.classList.remove('penuh');
                pilih.hidden = true;
                status.textContent = 'Naskah lengkap tidak bisa ditampilkan di browser ini. Catatan revisi tetap lengkap.';
            }
        }

        cari('[data-besar="+"]').addEventListener('click', () => ukur(besar * 1.25));
        cari('[data-besar="-"]').addEventListener('click', () => ukur(besar / 1.25));
        let lebar = 0;
        new ResizeObserver(() => {
            if (!akar || gulir.clientWidth === lebar) return;
            lebar = gulir.clientWidth;
            const sedangPas = Math.abs(besar - pas) < .01;
            hitungPas();
            if (sedangPas) ukur(pas);
        }).observe(gulir);

        const masukan = pilih.querySelector('input');
        masukan.addEventListener('change', async () => {
            if (!masukan.files[0]) return;
            const bytes = await bacaBilaSama(masukan.files[0], data.file);
            if (bytes) return tampilkan(bytes);
            status.textContent = 'Berkas ini berbeda dari yang diperiksa. Pilih berkas yang sama, atau periksa ulang bila sudah direvisi.';
        });
        // Baru saja diunggah: berkasnya masih ada di formulir, jadi tidak perlu dipilih lagi
        bacaBilaSama(document.getElementById('checker-file')?.files[0], data.file).catch(() => null).then((bytes) => {
            if (bytes) tampilkan(bytes);
            else pilih.hidden = false;
        });
    }
    window.siapkanNaskah = siapkan;
})();

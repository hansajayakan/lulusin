/*
 * Menggambar berkas Word di browser semirip mungkin dengan Word.
 *
 * docx-preview mengurus teks, tabel, dan gambar. Berkas ini melengkapi yang tidak ditanganinya: batas halaman,
 * tinggi baris menurut huruf, jarak paragraf, tab dan titik-titik daftar isi, letak gambar mengambang,
 * footer yang diwariskan antar-section, dan nomor halaman.
 *
 * Alurnya: XML disiapkan dan tiap paragraf diberi penanda -> digambar -> ukurannya dirapikan di DOM.
 */
(() => {
    const W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main';
    const M = 'http://schemas.openxmlformats.org/officeDocument/2006/math';
    const WP = 'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing';
    const TANDA = { awal: '_lulusin_p', akhir: '_lulusin_x', bagian: '_lulusin_s', lanjut: '_lulusin_l', gambar: '_lulusin_g', lunak: '_lulusin_h', tabel: '_lulusin_t' };
    const TAB = '\uE0F1', NOMOR = '\uE0F2', JUMLAH = '\uE0F3';  // huruf pengganti, ditukar lagi setelah digambar
    const PX = 96 / 72;
    const RAPAT = window.UJI_RAPAT ?? .0625;  // Word merapatkan spasi antarkata sampai seperempat lebarnya di teks rata kanan-kiri

    const anak = (el, nama) => el && [...el.children].find((c) => c.namespaceURI === W && c.localName === nama);
    const atribut = (el, nama) => el?.getAttributeNS(W, nama) || null;
    const nilai = (el) => atribut(el, 'val');
    const menyala = (el) => Boolean(el) && !['0', 'false', 'off'].includes(nilai(el));
    const semua = (el, nama, ns = W) => [...el.getElementsByTagNameNS(ns, nama)];
    const angka = (v) => (v === null || v === undefined || v === '' ? undefined : Number(v));
    const buat = (xml, nama, atr = {}) => {
        const el = xml.createElementNS(W, `w:${nama}`);
        Object.entries(atr).forEach(([k, v]) => el.setAttributeNS(W, `w:${k}`, v));
        return el;
    };

    // ---------- Aturan paragraf: bawaan dokumen < gaya tabel < gaya < penomoran < langsung ----------
    function sifatParagraf(pPr) {
        const s = {};
        if (!pPr) return s;
        const isi = (kunci, v) => { if (v !== undefined && !Number.isNaN(v)) s[kunci] = v; };
        const jarak = anak(pPr, 'spacing');
        if (jarak) {
            isi('before', menyalaAtr(jarak, 'beforeAutospacing') ? 280 : angka(atribut(jarak, 'before')));
            isi('after', menyalaAtr(jarak, 'afterAutospacing') ? 280 : angka(atribut(jarak, 'after')));
            if (atribut(jarak, 'beforeAutospacing')) s.otoAtas = menyalaAtr(jarak, 'beforeAutospacing');
            if (atribut(jarak, 'afterAutospacing')) s.otoBawah = menyalaAtr(jarak, 'afterAutospacing');
            if (atribut(jarak, 'line')) { s.line = Number(atribut(jarak, 'line')); s.rule = atribut(jarak, 'lineRule') || 'auto'; }
        }
        const masuk = anak(pPr, 'ind');
        if (masuk) {
            isi('left', angka(atribut(masuk, 'left') ?? atribut(masuk, 'start')));
            isi('right', angka(atribut(masuk, 'right') ?? atribut(masuk, 'end')));
            if (atribut(masuk, 'hanging')) s.first = -Number(atribut(masuk, 'hanging'));
            else isi('first', angka(atribut(masuk, 'firstLine')));
        }
        [['widowControl', 'janda'], ['keepNext', 'ikut'], ['keepLines', 'utuh']].forEach(([nama, kunci]) => {
            if (anak(pPr, nama)) s[kunci] = menyala(anak(pPr, nama));
        });
        if (anak(pPr, 'contextualSpacing')) s.rapat = menyala(anak(pPr, 'contextualSpacing'));
        if (anak(pPr, 'numPr')) {
            const id = nilai(anak(anak(pPr, 'numPr'), 'numId'));
            s.nomor = id === null ? s.nomor : { id, ilvl: nilai(anak(anak(pPr, 'numPr'), 'ilvl')) || '0' };
        }
        const tab = anak(pPr, 'tabs');
        if (tab) s.tabs = semua(tab, 'tab').map((t) => ({ pos: Number(atribut(t, 'pos')), jenis: nilai(t), isi: atribut(t, 'leader') }));
        return s;
    }
    const menyalaAtr = (el, nama) => ['1', 'true', 'on'].includes(atribut(el, nama));
    function gabung(...lapis) {
        const hasil = { tabs: [] };
        lapis.forEach((s) => {
            const { tabs, ...lain } = s;
            Object.assign(hasil, lain);
            (tabs || []).forEach((t) => {
                hasil.tabs = hasil.tabs.filter((x) => Math.abs(x.pos - t.pos) > 1);
                if (t.jenis !== 'clear') hasil.tabs.push(t);
            });
        });
        hasil.tabs.sort((a, b) => a.pos - b.pos);
        return hasil;
    }
    function bacaGaya(styles, numbering) {
        const gaya = new Map();
        let bawaan = null;
        if (styles) semua(styles, 'style').forEach((el) => {
            const id = atribut(el, 'styleId');
            gaya.set(id, { el, induk: nilai(anak(el, 'basedOn')) });
            if (atribut(el, 'type') === 'paragraph' && menyalaAtr(el, 'default')) bawaan = id;
        });
        const rantai = (id) => {
            const hasil = [];
            for (const lewat = new Set(); id && gaya.has(id) && !lewat.has(id); id = gaya.get(id).induk) { lewat.add(id); hasil.unshift(gaya.get(id).el); }
            return hasil;
        };
        const ingat = new Map();
        const sifatGaya = (id) => {
            if (!ingat.has(id)) ingat.set(id, gabung(...rantai(id).map((el) => sifatParagraf(anak(el, 'pPr')))));
            return ingat.get(id);
        };
        const ukuranGaya = (id) => rantai(id).map((el) => angka(nilai(anak(anak(el, 'rPr'), 'sz')))).filter(Boolean).at(-1);
        const def = styles && semua(styles, 'docDefaults')[0];
        const defP = def ? sifatParagraf(anak(anak(def, 'pPrDefault'), 'pPr')) : {};
        const defUkuran = def ? angka(nilai(anak(anak(anak(def, 'rPrDefault'), 'rPr'), 'sz'))) : undefined;
        const abstrak = new Map(), nomor = new Map();
        if (numbering) {
            semua(numbering, 'abstractNum').forEach((a) => abstrak.set(atribut(a, 'abstractNumId'), a));
            semua(numbering, 'num').forEach((n) => nomor.set(atribut(n, 'numId'), abstrak.get(nilai(anak(n, 'abstractNumId')))));
        }
        const sifatNomor = (n) => {
            const lvl = n && nomor.get(n.id) && semua(nomor.get(n.id), 'lvl').find((l) => atribut(l, 'ilvl') === n.ilvl);
            return lvl ? { ...sifatParagraf(anak(lvl, 'pPr')), nomor: n, akhiran: nilai(anak(lvl, 'suff')) || 'tab' } : {};
        };
        const nama = (id) => (nilai(anak(gaya.get(id)?.el, 'name')) || '').toLowerCase();
        return { nama, bawaan, sifatGaya, sifatNomor, ukuranGaya, defP, defUkuran: defUkuran || 20 };
    }
    function sifatUtuh(p, g) {
        const pPr = anak(p, 'pPr');
        const gaya = nilai(anak(pPr, 'pStyle')) || g.bawaan;
        const langsung = sifatParagraf(pPr), dariGaya = g.sifatGaya(gaya);
        const tabel = p.closest ? p.closest('tbl') : null;
        const gayaTabel = tabel ? g.sifatGaya(nilai(anak(anak(tabel, 'tblPr'), 'tblStyle'))) : {};
        const urut = langsung.nomor
            ? [g.defP, gayaTabel, dariGaya, g.sifatNomor(langsung.nomor), langsung]
            : [g.defP, gayaTabel, g.sifatNomor(dariGaya.nomor), dariGaya, langsung];
        const s = gabung(...urut);
        const ukuran = angka(nilai(anak(anak(pPr, 'rPr'), 'sz'))) || g.ukuranGaya(gaya) || g.defUkuran;
        return { ...s, gaya, ukuran: ukuran / 2, 
            rumus: semua(p, 'oMathPara', M).length ? semua(p, 'jc', M)[0]?.getAttributeNS(M, 'val') || 'center' : null,
            // Paragraf kosong yang hanya memuat akhir section tidak memakan tempat di Word
            nihil: Boolean(anak(pPr, 'sectPr')) && !semua(p, 'r').length };
    }

    // ---------- Persiapan XML ----------
    let id = 900000;
    function penanda(xml, nama) {
        const f = xml.createDocumentFragment();
        f.append(buat(xml, 'bookmarkStart', { id: String(id), name: nama }), buat(xml, 'bookmarkEnd', { id: String(id++) }));
        return f;
    }
    function tandaiAwal(xml, p, nama) {
        const pPr = anak(p, 'pPr');
        if (pPr) pPr.after(penanda(xml, nama));
        else p.prepend(penanda(xml, nama));
    }
    function pastikanPPr(xml, p) {
        if (!anak(p, 'pPr')) p.prepend(buat(xml, 'pPr'));
        return anak(p, 'pPr');
    }
    const sectPrDi = (el) => (el.localName === 'sectPr' ? el : el.localName === 'p' ? anak(anak(el, 'pPr'), 'sectPr') : null);

    function warisiHeaderFooter(sects) {
        const terakhir = new Map();
        sects.forEach((s) => {
            ['headerReference', 'footerReference'].forEach((nama) => ['default', 'first', 'even'].forEach((jenis) => {
                const ada = [...s.children].find((c) => c.localName === nama && atribut(c, 'type') === jenis);
                if (ada) terakhir.set(nama + jenis, ada);
                else if (terakhir.has(nama + jenis)) s.prepend(terakhir.get(nama + jenis).cloneNode(true));
            }));
        });
    }

    // Paragraf yang melintasi halaman dipecah menjadi dua di tempat Word memotongnya
    function pecahParagraf(xml, p, di, n) {
        const baru = p.cloneNode(false);
        const run = di.closest ? di.closest('r') : di.parentNode;
        const rPr = anak(run, 'rPr');
        const r = xml.createRange();
        r.setStartAfter(di);
        r.setEndAfter(p.lastChild);
        const sisa = r.extractContents();
        const pPr = anak(p, 'pPr');
        if (pPr) {
            baru.append(pPr.cloneNode(true));
            anak(pPr, 'sectPr')?.remove();
            anak(anak(baru, 'pPr'), 'numPr')?.remove();
        }
        baru.append(penanda(xml, TANDA.lanjut + n), sisa);
        const runBaru = semua(baru, 'r')[0];
        if (rPr && runBaru && !anak(runBaru, 'rPr')) runBaru.prepend(rPr.cloneNode(true));
        p.after(baru);
        di.remove();
        return baru;
    }

    // Word mencatat awal halaman sebagai <w:lastRenderedPageBreak>. Semuanya diubah menjadi pageBreakBefore,
    // satu-satunya bentuk yang selalu dipatuhi docx-preview.
    function aturHalaman(xml, body, sects, nomorP, sifat) {
        const elemen = [];
        const ratakan = (el) => {
            if (el.localName === 'sdt') [...(anak(el, 'sdtContent')?.children || [])].forEach(ratakan);
            else elemen.push(el);
        };
        [...body.children].forEach(ratakan);
        let kosong = true, bagian = 0, bagianBaru = false, halamanBaru = false, adaCatatan = false;
        const mulai = (p, lunak) => {
            const pPr = pastikanPPr(xml, p);
            anak(pPr, 'pageBreakBefore')?.remove();
            pPr.append(buat(xml, 'pageBreakBefore'));
            if (lunak) tandaiAwal(xml, p, TANDA.lunak);
            const s = sifat.get(nomorP.get(p));
            if (s && lunak && p.isConnected && !semua(p, 'bookmarkStart').some((b) => atribut(b, 'name')?.startsWith(TANDA.lanjut))) s.awalHalaman = true;
            kosong = true;
        };
        const pisah = (lunak) => {
            const p = buat(xml, 'p');
            mulai(p, lunak);
            p.append(penanda(xml, `${TANDA.awal}pisah`));
            return p;
        };
        const berisi = (x) => (x.localName === 't' && x.textContent.trim()) || ['drawing', 'pict', 'object'].includes(x.localName);

        for (const el of elemen) {
            if (halamanBaru) {
                halamanBaru = false;
                if (el.localName === 'p') mulai(el);
                else if (el.localName === 'tbl') { el.before(pisah()); kosong = true; }
            }
            if (bagianBaru) {
                bagianBaru = false;
                if (nilai(anak(sects[bagian], 'type')) !== 'continuous') {
                    if (el.localName === 'p') mulai(el);
                    else if (el.localName === 'tbl') { el.before(pisah()); kosong = true; }
                }
            }
            if (el.localName === 'p') {
                let p = el, adaIsi = false, keras = false;
                const akhirBagian = Boolean(sectPrDi(el));
                if (menyala(anak(anak(el, 'pPr'), 'pageBreakBefore'))) kosong = true;
                for (const x of semua(el, '*')) {
                    if (x.closest('txbxContent')) { if (x.localName === 'lastRenderedPageBreak') x.remove(); continue; }
                    if (berisi(x)) {
                        if (keras) { keras = false; }
                        adaIsi = true;
                        kosong = false;
                    } else if (x.localName === 'br' && atribut(x, 'type') === 'page') {
                        const sisa = xml.createRange();
                        sisa.setStartAfter(x);
                        sisa.setEndAfter(p.lastChild);
                        const f = sisa.cloneContents();
                        if (!akhirBagian && ![...f.querySelectorAll('*')].some((y) => berisi(y) || y.localName === 'br')) {
                            // Tidak ada isi sesudahnya: halaman baru dimulai oleh paragraf berikutnya
                            x.remove();
                            halamanBaru = true;
                            continue;
                        }
                        // Isi setelah pemisah halaman pindah ke paragraf baru di halaman berikutnya
                        p = pecahParagraf(xml, p, x, nomorP.get(el));
                        mulai(p);
                        adaIsi = false;
                        keras = true;
                    } else if (x.localName === 'lastRenderedPageBreak') {
                        adaCatatan = true;
                        if (kosong) x.remove();
                        else if (!adaIsi) { x.remove(); mulai(p, true); }
                        else { p = pecahParagraf(xml, p, x, nomorP.get(el)); mulai(p, true); }
                    }
                }
                if (akhirBagian) { bagian++; bagianBaru = true; }
            } else if (el.localName === 'tbl') {
                let tabel = el, pertama = true;
                for (const baris of [...el.children].filter((c) => c.localName === 'tr')) {
                    let diAwal = false, adaIsi = false;
                    for (const x of semua(baris, '*')) {
                        if (berisi(x)) adaIsi = true;
                        else if (x.localName === 'lastRenderedPageBreak') { adaCatatan = true; if (!adaIsi) diAwal = true; x.remove(); }
                    }
                    if (diAwal && !kosong) {
                        if (pertama) tabel.before(pisah(true));
                        else {
                            const baru = buat(xml, 'tbl');
                            ['tblPr', 'tblGrid'].forEach((n) => { if (anak(tabel, n)) baru.append(anak(tabel, n).cloneNode(true)); });
                            // Baris judul tabel diulang di halaman berikutnya, seperti di Word
                            [...tabel.children].filter((c) => c.localName === 'tr' && menyala(anak(anak(c, 'trPr'), 'tblHeader')))
                                .forEach((c) => baru.append(c.cloneNode(true)));
                            const sisa = [];
                            for (let b = baris; b; b = b.nextElementSibling) sisa.push(b);
                            baru.append(...sisa);
                            tabel.after(pisah(true), baru);
                            tabel = baru;
                        }
                    }
                    pertama = false;
                    kosong = false;
                }
            }
        }
        return adaCatatan;
    }

    // Hasil kolom PAGE di header/footer tersimpan sebagai angka mati; ditukar dengan nomor yang sebenarnya
    function tandaiNomorHalaman(xml) {
        const pengganti = (kode) => (/^\s*PAGE\b/i.test(kode) ? NOMOR : /^\s*(NUM|SECTION)PAGES\b/i.test(kode) ? JUMLAH : null);
        semua(xml, 'p').forEach((p) => {
            let kode = '', tahap = '', sudah = false;
            semua(p, '*').forEach((x) => {
                if (x.localName === 'fldChar') {
                    tahap = atribut(x, 'fldCharType');
                    if (tahap === 'begin') { kode = ''; sudah = false; }
                } else if (x.localName === 'instrText') kode += x.textContent;
                else if (x.localName === 't' && tahap === 'separate' && pengganti(kode)) {
                    x.textContent = sudah ? '' : pengganti(kode);
                    sudah = true;
                }
            });
        });
        semua(xml, 'fldSimple').forEach((f) => {
            const ganti = pengganti(atribut(f, 'instr') || '');
            if (ganti) semua(f, 't').forEach((t, i) => { t.textContent = i ? '' : ganti; });
        });
    }
    const gantiTab = (xml) => semua(xml, 'tab').filter((t) => t.parentNode.localName === 'r').forEach((t) => {
        const teks = buat(xml, 't');
        teks.textContent = TAB;
        t.replaceWith(teks);
    });

    function kumpulkanGambar(xml) {
        const daftar = [];
        semua(xml, 'r').forEach((run) => {
            const gambar = [...run.children].flatMap((c) => (c.localName === 'drawing' ? [...c.children] : []));
            gambar.forEach((g, urutan) => {
                if (g.localName !== 'anchor') return;
                const letak = (nama) => {
                    const el = semua(g, nama, WP)[0];
                    return { dari: el?.getAttribute('relativeFrom') || 'page', rata: semua(el || g, 'align', WP)[0]?.textContent,
                        geser: Number(semua(el || g, 'posOffset', WP)[0]?.textContent || 0) / 12700 };
                };
                const luas = semua(g, 'extent', WP)[0];
                const bungkus = [...g.children].find((c) => c.localName.startsWith('wrap'))?.localName || 'wrapNone';
                daftar.push({ urutan, x: letak('positionH'), y: letak('positionV'), bungkus,
                    w: Number(luas.getAttribute('cx')) / 12700, h: Number(luas.getAttribute('cy')) / 12700,
                    bawah: Number(g.getAttribute('distB') || 0) / 12700, kiri: Number(g.getAttribute('distL') || 0) / 12700,
                    kanan: Number(g.getAttribute('distR') || 0) / 12700, belakang: g.getAttribute('behindDoc') === '1' });
                run.before(penanda(xml, TANDA.gambar + (daftar.length - 1)));
            });
        });
        return daftar;
    }

    // ---------- Merapikan hasil gambar di DOM (naskah harus sudah tampil, skala 1) ----------
    const faktor = new Map();
    function tinggiHuruf(contoh) {
        const huruf = getComputedStyle(contoh).fontFamily;
        if (!faktor.has(huruf)) {
            const uji = document.createElement('b-uji');
            uji.textContent = 'Hg';
            uji.style.cssText = 'position:absolute;visibility:hidden;font-size:100px;line-height:normal;white-space:nowrap';
            contoh.append(uji);
            faktor.set(huruf, uji.getBoundingClientRect().height / 100);
            uji.remove();
        }
        return faktor.get(huruf);
    }
    function teksPertama(p) {
        const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
        while (w.nextNode()) if (w.currentNode.data.trim()) return w.currentNode.parentElement;
        return null;
    }
    function rapikanParagraf(daftarP, jumlahkan) {
        // Semua ukuran dibaca dulu, baru ditulis, supaya browser tidak menghitung ulang tata letak berkali-kali
        const baca = daftarP.map(({ p, s, potong }) => {
            const contoh = teksPertama(p);
            const acuan = contoh || p.querySelector('span') || p;
            return { p, s, potong, rata: getComputedStyle(p).textAlign === 'justify', f: tinggiHuruf(acuan), ukuran: contoh ? parseFloat(getComputedStyle(contoh).fontSize) / PX : s.ukuran };
        });
        const sebelah = new Map(baca.map((b) => [b.p, b]));
        baca.forEach(({ p, s, potong, rata, f, ukuran }) => {
            if (s.nihil) { p.style.cssText += ';height:0;min-height:0;margin:0;padding:0;overflow:hidden'; return; }
            const alami = f * ukuran;
            let tinggi = alami;
            if (s.rule === 'exact') { tinggi = s.line / 20; p.style.lineHeight = `${tinggi}pt`; }
            else if (s.rule === 'atLeast') { tinggi = Math.max(alami, s.line / 20); p.style.lineHeight = `${tinggi}pt`; }
            else { tinggi = alami * (s.line || 240) / 240; p.style.lineHeight = String(f * (s.line || 240) / 240); }
            p.style.fontSize = `${ukuran}pt`;
            p.style.minHeight = `${tinggi}pt`;
            const jarakAtas = (el) => {
                const x = sebelah.get(el);
                return !x || x.potong.lanjutan || x.s.awalHalaman || (x.s.rapat && sebelah.get(el.previousElementSibling)?.s.gaya === x.s.gaya) ? 0 : (x.s.before || 0) / 20;
            };
            const jarakBawah = (el) => {
                const x = sebelah.get(el);
                return !x || x.potong.bersambung || (x.s.rapat && sebelah.get(el.nextElementSibling)?.s.gaya === x.s.gaya) ? 0 : (x.s.after || 0) / 20;
            };
            const bawah = jarakBawah(p);
            // Jarak antara dua paragraf adalah yang terbesar dari keduanya, bukan jumlahnya
            const atas = jumlahkan ? jarakAtas(p) : Math.max(0, jarakAtas(p) - jarakBawah(p.previousElementSibling));
            // Padding, bukan margin: margin ikut melebur dengan tepi halaman dan sel tabel
            p.style.marginTop = p.style.marginBottom = '0';
            p.style.boxSizing = 'content-box';
            p.style.paddingTop = `${atas}pt`;
            p.style.paddingBottom = `${bawah}pt`;
            p.style.marginLeft = `${(s.left || 0) / 20}pt`;
            p.style.marginRight = `${(s.right || 0) / 20}pt`;
            p.style.textIndent = potong.lanjutan ? '0' : `${(s.first || 0) / 20}pt`;
            if (s.first < 0) p.style.setProperty('--gantung', `${-s.first / 20}pt`);
            if (s.rumus) {
                // Rumus tersendiri: tinggi pecahannya ditambah kelebihan spasi satu baris biasa
                p.classList.add('rumus');
                if (!['left', 'right'].includes(s.rumus)) { p.style.textAlign = 'center'; p.style.textIndent = '0'; }
                p.querySelectorAll('ms').forEach((el) => { el.textContent = el.textContent.replace(/\s*([=+\u2212×÷<>≤≥-])\s*/g, '\u2005$1\u2005').replace(/-/g, '\u2212'); });
                p.style.lineHeight = String(f);
                p.style.minHeight = `${tinggi}pt`;
                p.style.paddingBottom = `${bawah + Math.max(0, tinggi - alami)}pt`;
                return;
            }
            // Word menaruh kelebihan spasi baris di bawah huruf, CSS membaginya atas dan bawah
            if (s.rule !== 'exact' && tinggi > alami) p.style.top = `${(alami - tinggi) / 2}pt`;
            if (potong.lanjutan) p.classList.add('lanjutan');
            if (rata && !p.closest('td')) p.style.wordSpacing = `${-RAPAT * ukuran}pt`;
            if (potong.bersambung && rata) p.style.textAlignLast = 'justify';
        });
    }
    // Garis tabel setengah poin digambar browser setebal satu piksel; selisihnya menumpuk di tabel panjang
    function rapikanBarisTabel(isi) {
        const sel = [...isi.querySelectorAll('article td')].filter((el) => el.lastElementChild?.localName === 'p' && getComputedStyle(el).borderTopWidth === '1px');
        sel.forEach((el) => { el.lastElementChild.style.marginBottom = '-.33px'; });
    }
    // Spasi di ujung potongan ikut dihitung saat meratakan baris, jadi dibuang
    function buangSpasiAkhir(p) {
        const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
        let akhir = null;
        while (w.nextNode()) if (w.currentNode.data) akhir = w.currentNode;
        if (akhir) akhir.data = akhir.data.replace(/ +$/, '');
    }
    // Potongan sebelum batas halaman yang dicatat Word selalu berakhir dengan baris penuh. Bila di sini tersisa
    // satu-dua kata, spasinya dirapatkan sedikit lagi sampai kata itu naik.
    function penuhiPotongan(daftarP) {
        daftarP.filter(({ potong }) => potong.bersambung).forEach(({ p }) => buangSpasiAkhir(p));
        daftarP.filter(({ p, potong }) => potong.bersambung && p.style.wordSpacing).forEach(({ p }) => {
            const awal = parseFloat(p.style.wordSpacing), ukuran = parseFloat(p.style.fontSize);
            p.style.textAlignLast = 'left';
            const n = barisTeks(p).length, r = document.createRange();
            const di = n > 1 && hurufDi(p, barisTeks(p).at(-1).top);
            if (di) {
                r.setStart(...di);
                r.setEndAfter(p.lastChild);
                const kotak = [...r.getClientRects()].filter((k) => k.width);
                const lebar = Math.max(...kotak.map((k) => k.right)) - Math.min(...kotak.map((k) => k.left));
                if (lebar < p.getBoundingClientRect().width * .5) {
                    let v = awal;
                    while (barisTeks(p).length === n && v > -ukuran * .11) { v -= ukuran * .008; p.style.wordSpacing = `${v}pt`; }
                    if (barisTeks(p).length === n) p.style.wordSpacing = `${awal}pt`;
                }
            }
            p.style.textAlignLast = 'justify';
        });
    }
    // Kotak teks lama (VML), misalnya nomor halaman di footer: letaknya dihitung dari halaman
    function rapikanKotakTeks(isi) {
        const kerja = [...isi.querySelectorAll('section svg')].map((svg) => {
            svg.dataset.asal ??= svg.getAttribute('style') || '';
            const gaya = Object.fromEntries(svg.dataset.asal.split(';').map((x) => x.split(':').map((y) => y.trim())));
            const halaman = svg.closest('section'), p = svg.closest('p');
            if (gaya.position !== 'absolute' || !p) return null;
            const H = halaman.getBoundingClientRect(), K = p.getBoundingClientRect(), cs = getComputedStyle(halaman);
            const pt = (v) => (/pt$/.test(v || '') ? parseFloat(v) : /in$/.test(v || '') ? parseFloat(v) * 72 : 0);
            const hitung = (sumbu, geser, besar, total, mulai, selesai, titik) => {
                const acuan = gaya[`mso-position-${sumbu}-relative`] || 'text', rata = gaya[`mso-position-${sumbu}`];
                const [awal, luas] = acuan === 'page' ? [0, total] : acuan === 'margin' ? [mulai, total - mulai - selesai] : [titik, total - mulai - selesai];
                if (rata === 'center') return awal + (luas - besar) / 2 - titik;
                if (['right', 'bottom'].includes(rata)) return awal + luas - besar - titik;
                return awal + pt(geser) - titik;
            };
            const pad = (sisi) => parseFloat(cs[`padding${sisi}`]) / PX;
            return { svg, w: pt(gaya.width), h: pt(gaya.height),
                x: hitung('horizontal', gaya['margin-left'], pt(gaya.width), H.width / PX, pad('Left'), pad('Right'), (K.left - H.left) / PX),
                y: hitung('vertical', gaya['margin-top'], pt(gaya.height), H.height / PX, pad('Top'), pad('Bottom'), (K.top - H.top) / PX) };
        }).filter(Boolean);
        kerja.forEach(({ svg, w, h, x, y }) => {
            Object.assign(svg.style, { margin: '0', left: `${x}pt`, top: `${y}pt`, overflow: 'visible' });
            if (w && h) { svg.setAttribute('width', `${w}pt`); svg.setAttribute('height', `${h}pt`); }
        });
    }
    // Berkas yang pernah ditata Word menyimpan lebar kolom yang sebenarnya, jadi browser tidak perlu menebak
    function patokKolom(isi) {
        isi.querySelectorAll('article table').forEach((t) => {
            const kolom = [...t.querySelectorAll(':scope > colgroup > col')].map((c) => parseFloat(c.style.width));
            if (!kolom.length || !kolom.every((w) => w > 0)) return;
            t.style.tableLayout = 'fixed';
            t.style.width = `${kolom.reduce((a, b) => a + b, 0)}pt`;
            // Garis tabel di Word tidak mengurangi lebar isi sel
            const sel = [...t.querySelectorAll(':scope > tr > td, :scope > tbody > tr > td')].map((el) => {
                const cs = getComputedStyle(el);
                return [el, ...['Left', 'Right'].map((x) => Math.max(0, parseFloat(cs[`padding${x}`]) - parseFloat(cs[`border${x}Width`]) / 2 - .2))];
            });
            sel.forEach(([el, kiri, kanan]) => { el.style.paddingLeft = `${kiri}px`; el.style.paddingRight = `${kanan}px`; });
        });
    }
    // Di Word gaya paragraf mengalahkan gaya tabel; di CSS keduanya sama kuat dan yang terakhir menang
    function dahulukanGayaTabel(gaya) {
        gaya.querySelectorAll('style').forEach((el) => {
            // Penghitung nomor bab dan daftar dipasang di akar naskah supaya berlanjut antarhalaman
            if (el.textContent.includes('counter-reset')) el.textContent = el.textContent.replace(/[^{}]+(\{\s*counter-reset)/, '.naskah $1');
            const lembar = el.sheet;
            if (!lembar) return;
            const tabel = [...lembar.cssRules].filter((x) => /^table\.\S+ (p|span)$/.test(x.selectorText || '')).map((x) => x.cssText);
            if (!tabel.length) return;
            el.textContent = `${tabel.join('\n')}\n${[...lembar.cssRules].map((x) => x.cssText).filter((x) => !tabel.includes(x)).join('\n')}`;
        });
    }
    function rapikanTab(isi, daftarP, bawaan) {
        const w = document.createTreeWalker(isi, NodeFilter.SHOW_TEXT), temuan = [];
        while (w.nextNode()) if (w.currentNode.data.includes(TAB)) temuan.push(w.currentNode);
        const tab = [];
        temuan.forEach((simpul) => {
            const f = document.createDocumentFragment();
            simpul.data.split(TAB).forEach((potong, i) => {
                if (i) {
                    const el = document.createElement('b-tab');
                    el.textContent = '\t';
                    f.append(el);
                    tab.push(el);
                }
                if (potong) f.append(potong);
            });
            simpul.replaceWith(f);
        });
        const sifat = new Map(daftarP.map((d) => [d.p, d.s]));
        tab.forEach((el, i) => {
            const p = el.closest('p');
            const s = sifat.get(p) || { tabs: [] };
            const kiri = p.getBoundingClientRect().left / PX - (s.left || 0) / 20;
            const x = el.getBoundingClientRect().left / PX - kiri;
            const henti = s.tabs.map((t) => ({ ...t, pos: t.pos / 20 }));
            if (s.left && s.first < 0) henti.push({ pos: s.left / 20, jenis: 'left' });
            henti.sort((a, b) => a.pos - b.pos);
            const tujuan = henti.find((t) => t.pos > x + .5 && t.jenis !== 'bar') || { pos: (Math.floor((x + .5) / bawaan) + 1) * bawaan, jenis: 'left' };
            let lebar = tujuan.pos - x;
            if (['right', 'end', 'center', 'decimal'].includes(tujuan.jenis)) {
                const r = document.createRange();
                r.setStartAfter(el);
                if (tab[i + 1]?.closest('p') === p) r.setEndBefore(tab[i + 1]);
                else r.setEndAfter(p.lastChild);
                const kotak = [...r.getClientRects()].filter((k) => k.width);
                const teks = kotak.length ? (Math.max(...kotak.map((k) => k.right)) - Math.min(...kotak.map((k) => k.left))) / PX : 0;
                lebar -= tujuan.jenis === 'center' ? teks / 2 : teks;
            }
            el.style.width = `${Math.max(1, lebar - .05)}pt`;
            if (['dot', 'middleDot'].includes(tujuan.isi)) el.classList.add('titik');
            else if (['hyphen', 'underscore', 'heavy'].includes(tujuan.isi)) el.classList.add('garisan');
        });
    }
    // Gambar mengambang dilepas dulu, supaya tinggi paragrafnya terukur tanpa gambar itu
    function lepasGambar(isi, daftar) {
        const lepas = daftar.flatMap((g, n) => [...isi.querySelectorAll(`[id="${TANDA.gambar}${n}"]`)].map((tanda) => (
            { g, tanda, el: [...(tanda.nextElementSibling?.querySelectorAll(':scope > div') || [])][g.urutan] })));
        lepas.forEach(({ el }) => el?.remove());
        return lepas.filter(({ el }) => el);
    }
    function rapikanGambar(lepas) {
        lepas.forEach(({ g, tanda, el }) => {
            const p = tanda.closest('p'), halaman = tanda.closest('section');
            if (!p || !halaman) return;
            const H = halaman.getBoundingClientRect(), K = p.getBoundingClientRect(), cs = getComputedStyle(halaman);
            const pad = (sisi) => parseFloat(cs[`padding${sisi}`]) / PX;
            const lebar = H.width / PX, tinggi = H.height / PX;
            const bidang = (dari, mulai, selesai, total, titik) => {
                if (['page'].includes(dari)) return [0, total];
                if (['leftMargin', 'topMargin', 'insideMargin'].includes(dari)) return [0, mulai];
                if (['rightMargin', 'bottomMargin', 'outsideMargin'].includes(dari)) return [total - selesai, selesai];
                if (['paragraph', 'line', 'character'].includes(dari)) return [titik, 0];
                return [mulai, total - mulai - selesai];
            };
            const hitung = (a, [awal, luas], besar) => {
                if (!a.rata) return awal + a.geser;
                if (a.rata === 'center') return awal + (luas - besar) / 2;
                return ['right', 'bottom', 'outside'].includes(a.rata) ? awal + luas - besar : awal;
            };
            const geserP = parseFloat(p.style.top) || 0, atasP = (K.top - H.top) / PX - geserP;
            const x = hitung(g.x, bidang(g.x.dari, pad('Left'), pad('Right'), lebar, (K.left - H.left) / PX), g.w);
            const y = hitung(g.y, bidang(g.y.dari, pad('Top'), pad('Bottom'), tinggi, atasP), g.h);
            Object.assign(el.style, { width: `${g.w}pt`, height: `${g.h}pt`, textAlign: 'left', display: 'block', margin: '0' });
            const tengahKolom = (pad('Left') + lebar - pad('Right')) / 2;
            if (['wrapSquare', 'wrapTight', 'wrapThrough'].includes(g.bungkus)) {
                const diKiri = x + g.w / 2 <= tengahKolom;
                p.prepend(el);
                Object.assign(el.style, { position: 'relative', left: '0', top: '0', float: diKiri ? 'left' : 'right',
                    marginTop: `${Math.max(0, y - atasP)}pt`, marginBottom: `${g.bawah}pt` });
                if (diKiri) Object.assign(el.style, { marginLeft: `${x - (K.left - H.left) / PX}pt`, marginRight: `${g.kanan}pt` });
                else Object.assign(el.style, { marginRight: `${(K.right - H.left) / PX - x - g.w}pt`, marginLeft: `${g.kiri}pt` });
                return;
            }
            p.append(el);
            Object.assign(el.style, { position: 'absolute', left: `${x - (K.left - H.left) / PX}pt`, top: `${y - atasP - geserP}pt`,
                float: 'none', zIndex: g.belakang && g.bungkus === 'wrapNone' ? '-1' : '1' });
            if (g.bungkus === 'wrapTopAndBottom') {
                const selesai = y + g.h + g.bawah - atasP, isiP = K.height / PX;
                const baris = parseFloat(getComputedStyle(p).lineHeight) / PX || 14;
                if (selesai <= 0) return;
                if (teksPertama(p) && y - atasP < baris * .6) p.style.paddingTop = `${selesai}pt`;
                else p.style.marginBottom = `${Math.max(0, selesai - isiP)}pt`;
            }
        });
    }
    // Posisi (simpul, geser) huruf pertama yang letaknya di `y` atau lebih bawah
    function hurufDi(p, y) {
        const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), r = document.createRange();
        const atas = (simpul, i) => {
            r.setStart(simpul, i);
            r.setEnd(simpul, i + 1);
            const k = r.getClientRects();
            return k.length ? k[k.length - 1].top : null;
        };
        while (w.nextNode()) {
            const t = w.currentNode;
            r.selectNodeContents(t);
            const kotak = r.getClientRects();
            if (!kotak.length || Math.max(...[...kotak].map((k) => k.top)) < y - 1) continue;
            let a = 0, b = t.length - 1;
            while (a < b) {
                const m = (a + b) >> 1, v = atas(t, m);
                if (v !== null && v < y - 1) a = m + 1;
                else b = m;
            }
            while (a < t.length && t.data[a] === ' ') a++;
            if (a < t.length) return [t, a];
        }
        return null;
    }
    function barisTeks(p) {
        const r = document.createRange(), baris = [];
        r.selectNodeContents(p);
        [...r.getClientRects()].filter((k) => k.width > .5 && k.height > 3).sort((a, b) => a.top - b.top).forEach((k) => {
            const l = baris.at(-1);
            if (l && k.top < l.bottom - Math.min(k.height, l.bottom - l.top) * .4) l.bottom = Math.max(l.bottom, k.bottom);
            else baris.push({ top: k.top, bottom: k.bottom });
        });
        return baris;
    }
    function potongParagraf(p, y) {
        const di = hurufDi(p, y);
        if (!di) return null;
        const r = document.createRange();
        r.setStart(...di);
        r.setEndAfter(p.lastChild);
        const baru = p.cloneNode(false);
        baru.append(r.extractContents());
        Object.assign(baru.style, { paddingTop: '0', textIndent: '0' });
        baru.classList.add('lanjutan');
        p.style.paddingBottom = '0';
        buangSpasiAkhir(p);
        if (getComputedStyle(p).textAlign === 'justify') p.style.textAlignLast = 'justify';
        return baru;
    }
    // Memindahkan isi `wadah` yang melewati `batas` ke daftar yang dikembalikan
    function potongIsi(wadah, batas, sifat, bolehKosong) {
        const isi = [...wadah.children];
        const i = isi.findIndex((c) => c.getBoundingClientRect().bottom - (parseFloat(getComputedStyle(c).paddingBottom) || 0) > batas + 1
            && (c.localName !== 'p' || !barisTeks(c).length || barisTeks(c).at(-1).bottom > batas + 1));
        if (i < 0) return [];
        const c = isi[i];
        let sisa = null;
        if (c.localName === 'p') {
            const s = sifat.get(c) || {}, baris = barisTeks(c);
            let muat = baris.filter((b) => b.bottom <= batas + 1).length;
            if (s.utuh) muat = 0;
            else if (s.janda !== false) {
                if (baris.length - muat < 2) muat = baris.length - 2;
                if (muat < 2) muat = 0;
            }
            if (muat > 0 && muat < baris.length) {
                sisa = potongParagraf(c, baris[muat].top);
                if (sisa) sifat.set(sisa, s);
            }
        } else if (c.localName === 'table') {
            const baris = [...c.rows], b = baris.findIndex((x) => x.getBoundingClientRect().bottom > batas + 1);
            if (b >= 0) {
                sisa = c.cloneNode(false);
                c.querySelectorAll(':scope > colgroup').forEach((g) => sisa.append(g.cloneNode(true)));
                const x = baris[b], belah = x.cloneNode(false);
                const bagian = [...x.cells].map((sel) => [sel, potongIsi(sel, batas, sifat, true)]);
                // Baris dipotong hanya bila tiap sel yang meluber menyisakan isi di halaman ini
                const adaDiAtas = bagian.some(([sel]) => sel.textContent.trim());
                if (adaDiAtas) {
                    bagian.forEach(([sel, isiSel]) => { const baru = sel.cloneNode(false); baru.append(...isiSel); belah.append(baru); });
                    sisa.append(belah, ...baris.slice(b + 1));
                } else {
                    bagian.forEach(([sel, isiSel]) => sel.append(...isiSel));
                    sisa.append(...baris.slice(b));
                }
                if (!c.rows.length) { c.replaceWith(sisa); sisa = null; }
            }
        }
        let awal = sisa ? i + 1 : i;
        // Judul (keepNext) tidak boleh tertinggal sendirian di dasar halaman
        while (!sisa && awal > 0 && sifat.get(isi[awal - 1])?.ikut) awal--;
        if (!sisa && awal === 0 && !bolehKosong) return [];
        const pindah = [...wadah.children].slice(awal);
        return sisa ? [sisa, ...pindah] : pindah;
    }
    // Spasi kosong di bawah baris terakhir tidak ikut dihitung Word, jadi tidak boleh meninggikan halaman
    function rapatkanDasar(isi) {
        isi.querySelectorAll('section.docx').forEach((h) => {
            const lebih = h.getBoundingClientRect().height - parseFloat(h.style.minHeight) * PX;
            const p = [...h.querySelectorAll(':scope > article')].filter((a) => a.children.length).at(-1);
            if (!p || lebih < .5) return;
            const baris = barisTeks(p.lastElementChild), dasar = baris.length ? baris.at(-1).bottom : p.lastElementChild.getBoundingClientRect().top;
            const kosong = p.getBoundingClientRect().bottom - dasar;
            p.style.marginBottom = `${-Math.min(lebih, Math.max(0, kosong))}px`;
        });
    }
    function penandaLunak() {
        const el = document.createElement('span');
        el.id = TANDA.lunak;
        return el;
    }
    function bagiHalaman(isi, sifat, adaCatatan) {
        const isiPertama = (h) => h?.querySelector(':scope > article')?.firstElementChild;
        const halaman = [...isi.querySelectorAll('section.docx')];
        for (let i = 0; i < halaman.length && halaman.length < 1000; i++) {
            const h = halaman[i], semuaArtikel = [...h.querySelectorAll(':scope > article')];
            if (!semuaArtikel.length || semuaArtikel.some((a) => a.style.columnCount)) continue;
            const cs = getComputedStyle(h), H = h.getBoundingClientRect(), tinggi = parseFloat(h.style.minHeight) * PX;
            const kaki = h.querySelector(':scope > footer'), catatan = h.querySelector(':scope > ol');
            let batas = H.top + tinggi - parseFloat(cs.paddingBottom);
            if (kaki) batas -= parseFloat(getComputedStyle(kaki).marginBottom) + kaki.getBoundingClientRect().height;
            if (catatan) batas -= catatan.getBoundingClientRect().height;
            const depan = isiPertama(halaman[i + 1]);
            const mengalir = Boolean(depan?.querySelector(`[id="${TANDA.lunak}"]`));
            // Halaman berikutnya sudah dimulai dengan tegas: lebih satu baris lebih baik daripada satu halaman nyaris kosong
            if (adaCatatan && !mengalir && semuaArtikel.at(-1).getBoundingClientRect().bottom <= batas + 40) continue;
            const ke = semuaArtikel.findIndex((a) => a.getBoundingClientRect().bottom > batas + 1);
            if (ke < 0) continue;
            const artikel = semuaArtikel[ke], pindah = potongIsi(artikel, batas, sifat, ke > 0);
            if (!pindah.length) continue;
            if (pindah[0].localName === 'p' && !pindah[0].classList.contains('lanjutan')) pindah[0].style.paddingTop = '0';
            if (mengalir) {
                const akhir = pindah.at(-1);
                if (akhir.localName === 'p' && depan.classList.contains('lanjutan') && akhir.dataset.k === depan.dataset.k) {
                    akhir.append(...depan.childNodes);
                    Object.assign(akhir.style, { paddingBottom: depan.style.paddingBottom, textAlignLast: depan.style.textAlignLast });
                    depan.remove();
                }
                const artikelDepan = halaman[i + 1].querySelector(':scope > article');
                artikelDepan.prepend(...pindah);
                artikelDepan.before(...semuaArtikel.slice(ke + 1));
                pindah[0].prepend(penandaLunak());
                continue;
            }
            const baru = h.cloneNode(false), lembar = artikel.cloneNode(false);
            h.querySelectorAll(':scope > header').forEach((x) => baru.append(x.cloneNode(true)));
            lembar.append(...pindah);
            baru.append(lembar, ...semuaArtikel.slice(ke + 1));
            if (kaki) baru.append(kaki.cloneNode(true));
            if (catatan) baru.append(catatan);
            h.after(baru);
            halaman.splice(i + 1, 0, baru);
        }
    }
    // Baris terakhir tidak direnggangkan browser, jadi spasi yang dirapatkan dikembalikan bila masih muat
    function longgarkanBarisAkhir(isi) {
        const kerja = [...isi.querySelectorAll('article p')].filter((p) => p.style.wordSpacing && p.style.textAlignLast !== 'justify').map((p) => {
            const baris = barisTeks(p);
            return baris.length ? { p, di: hurufDi(p, baris.at(-1).top), n: baris.length } : null;
        }).filter((k) => k?.di);
        kerja.forEach(({ p, di, n }) => {
            const semula = p.style.wordSpacing, tinggi = p.getBoundingClientRect().height;
            const melar = () => p.getBoundingClientRect().height > tinggi + 2;
            if (n === 1) {
                p.style.wordSpacing = '0';
                if (melar()) p.style.wordSpacing = semula;
                return;
            }
            const w = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), akhir = [];
            w.currentNode = di[0];
            const mulai = di[1] ? di[0].splitText(di[1]) : di[0];
            for (w.currentNode = mulai; w.currentNode;) { akhir.push(w.currentNode); if (!w.nextNode()) break; }
            const longgar = akhir.map((t) => {
                const el = document.createElement('b-akhir');
                el.style.wordSpacing = '0';
                t.replaceWith(el);
                el.append(t);
                return el;
            });
            if (melar()) longgar.forEach((el) => { el.style.wordSpacing = semula; });
        });
    }
    function angkaHalaman(n, bentuk) {
        const romawi = (v) => [[1000, 'm'], [900, 'cm'], [500, 'd'], [400, 'cd'], [100, 'c'], [90, 'xc'], [50, 'l'], [40, 'xl'], [10, 'x'], [9, 'ix'], [5, 'v'], [4, 'iv'], [1, 'i']]
            .reduce((h, [b, s]) => { while (v >= b) { h += s; v -= b; } return h; }, '');
        const huruf = (v) => String.fromCharCode(97 + (v - 1) % 26).repeat(Math.ceil(v / 26));
        return { lowerRoman: romawi(n), upperRoman: romawi(n).toUpperCase(), lowerLetter: huruf(n), upperLetter: huruf(n).toUpperCase() }[bentuk] || String(n);
    }
    // Section tiap halaman, dipakai juga untuk menandai margin yang salah
    function bagianHalaman(halaman) {
        let bagian = 0;
        return halaman.map((h) => {
            const tanda = [...h.querySelectorAll(`[id^="${TANDA.bagian}"]`)];
            const nomor = tanda.map((t) => Number(t.id.slice(TANDA.bagian.length)));
            // Halaman yang diawali tabel punya satu paragraf pemisah tanpa tinggi di depannya
            const pertama = [...h.querySelectorAll('article p')].find((p) => !p.querySelector(`[id="${TANDA.awal}pisah"]`));
            if (tanda.length && tanda[0].closest('p') === pertama) bagian = nomor[0];
            const ini = bagian;
            if (nomor.length) bagian = nomor.at(-1);
            return ini;
        });
    }
    function isiNomorHalaman(halaman, bagian, penomoran) {
        let n = 0;
        halaman.forEach((h, i) => {
            const pg = penomoran[bagian[i]] || {};
            const baru = i === 0 || bagian[i] !== bagian[i - 1];
            n = baru && pg.mulai !== undefined ? pg.mulai : n + 1;
            const w = document.createTreeWalker(h, NodeFilter.SHOW_TEXT);
            while (w.nextNode()) if (/[\uE0F2\uE0F3]/.test(w.currentNode.data)) {
                w.currentNode.data = w.currentNode.data.replaceAll(NOMOR, angkaHalaman(n, pg.bentuk)).replaceAll(JUMLAH, String(halaman.length));
            }
        });
    }

    async function gambarWord(bytes, dicari) {
        const zip = await window.JSZip.loadAsync(bytes);
        const baca = async (nama) => {
            const f = zip.file(nama);
            return f ? new DOMParser().parseFromString(await f.async('string'), 'application/xml') : null;
        };
        const tulis = (nama, xml) => zip.file(nama, new XMLSerializer().serializeToString(xml));
        const [xml, styles, numbering, settings] = await Promise.all(
            ['word/document.xml', 'word/styles.xml', 'word/numbering.xml', 'word/settings.xml'].map(baca));
        const body = xml && semua(xml, 'body')[0];
        if (!body) throw new Error('Isi dokumen tidak terbaca');

        const g = bacaGaya(styles, numbering);
        const nomorP = new Map(), sifat = new Map();
        semua(body, 'p').forEach((p, n) => {
            nomorP.set(p, n);
            sifat.set(n, sifatUtuh(p, g));
            // Paragraf tanpa gaya memakai gaya bawaan; docx-preview tidak menerapkannya dengan benar
            if (g.bawaan && !anak(anak(p, 'pPr'), 'pStyle')) pastikanPPr(xml, p).prepend(buat(xml, 'pStyle', { val: g.bawaan }));
            // Word tidak mewarnai tautan di daftar isi
            if (/^(toc \d|table of figures)/.test(g.nama(sifat.get(n).gaya))) semua(p, 'rStyle').forEach((x) => { if (g.nama(nilai(x)) === 'hyperlink') x.remove(); });
            tandaiAwal(xml, p, TANDA.awal + n);
            if (dicari.has(n)) p.append(penanda(xml, TANDA.akhir + n));
        });
        const sects = [...body.children].map(sectPrDi).filter(Boolean);
        warisiHeaderFooter(sects);
        const penomoran = sects.map((s) => ({ mulai: angka(atribut(anak(s, 'pgNumType'), 'start')), bentuk: atribut(anak(s, 'pgNumType'), 'fmt') }));
        let bagian = 0, perlu = true;
        for (const el of [...body.children]) {
            const p = el.localName === 'p' ? el : semua(el, 'p')[0];
            if (perlu && p) { tandaiAwal(xml, p, TANDA.bagian + bagian); perlu = false; }
            if (el.localName === 'p' && sectPrDi(el)) { bagian++; perlu = true; }
        }
        const gambar = kumpulkanGambar(xml);
        const adaCatatan = aturHalaman(xml, body, sects, nomorP, sifat);
        // Letak tabel dari margin. Word lama (mode < 15) mengukurnya dari isi sel, bukan dari garisnya
        const mode = settings && semua(settings, 'compatSetting').find((c) => atribut(c, 'name') === 'compatibilityMode');
        semua(body, 'tbl').forEach((t) => {
            const p = semua(t, 'p')[0], pr = anak(t, 'tblPr'), masuk = anak(pr, 'tblInd');
            if (!p || p.closest('tbl') !== t || ['center', 'right', 'end'].includes(nilai(anak(pr, 'jc')))) return;
            const pad = Number(mode ? nilai(mode) : 12) < 15 ? 108 : 0;
            tandaiAwal(xml, p, TANDA.tabel + ((atribut(masuk, 'type') === 'pct' ? 0 : angka(atribut(masuk, 'w')) || 0) - pad));
        });
        gantiTab(xml);
        tulis('word/document.xml', xml);
        await Promise.all(Object.keys(zip.files).filter((n) => /^word\/(header|footer)\d*\.xml$/.test(n)).map(async (nama) => {
            const x = await baca(nama);
            tandaiNomorHalaman(x);
            semua(x, 'p').forEach((p, i) => {
                const kunci = `${nama.replace(/\W/g, '_')}_${i}`;
                sifat.set(kunci, sifatUtuh(p, g));
                if (g.bawaan && !anak(anak(p, 'pPr'), 'pStyle')) pastikanPPr(x, p).prepend(buat(x, 'pStyle', { val: g.bawaan }));
                tandaiAwal(x, p, TANDA.awal + kunci);
            });
            gantiTab(x);
            tulis(nama, x);
        }));

        const isi = document.createElement('div'), gaya = document.createElement('div');
        isi.className = 'naskah';
        await window.docx.renderAsync(await zip.generateAsync({ type: 'blob', compression: 'STORE' }), isi, gaya, {
            inWrapper: false, ignoreLastRenderedPageBreak: false, renderAltChunks: false, renderComments: false,
        });
        const tabBawaan = angka(nilai(settings && semua(settings, 'defaultTabStop')[0])) || 720;

        const jumlahkan = Boolean(settings && semua(settings, 'doNotUseHTMLParagraphAutoSpacing')[0]);
        function rapikan() {
            const daftarP = [];
            isi.querySelectorAll(`[id^="${TANDA.awal}"], [id^="${TANDA.lanjut}"]`).forEach((t) => {
                const lanjutan = t.id.startsWith(TANDA.lanjut);
                const kunci = t.id.slice((lanjutan ? TANDA.lanjut : TANDA.awal).length);
                const p = t.closest('p');
                if (kunci === 'pisah') { p.style.cssText += ';min-height:0;height:0;margin:0'; return; }
                const s = sifat.get(Number.isNaN(Number(kunci)) ? kunci : Number(kunci));
                if (s) p.dataset.k = kunci;
                if (s) daftarP.push({ p, s, kunci, potong: { lanjutan, bersambung: false } });
            });
            daftarP.forEach((d, i) => { if (d.potong.lanjutan && daftarP[i - 1]?.kunci === d.kunci) daftarP[i - 1].potong.bersambung = true; });
            dahulukanGayaTabel(gaya);
            if (adaCatatan) patokKolom(isi);
            isi.querySelectorAll(`[id^="${TANDA.tabel}"]`).forEach((t) => {
                t.closest('table').style.marginInlineStart = `${Number(t.id.slice(TANDA.tabel.length)) / 20}pt`;
            });
            const lepas = lepasGambar(isi, gambar);
            rapikanParagraf(daftarP, jumlahkan);
            rapikanBarisTabel(isi);
            penuhiPotongan(daftarP);
            rapikanTab(isi, daftarP, tabBawaan / 20);
            rapikanGambar(lepas);
            rapikanKotakTeks(isi);
            bagiHalaman(isi, new Map(daftarP.map((d) => [d.p, d.s])), adaCatatan);
            longgarkanBarisAkhir(isi);
            rapatkanDasar(isi);
            rapikanKotakTeks(isi);
            const halaman = [...isi.querySelectorAll('section.docx')], bagian = bagianHalaman(halaman);
            isiNomorHalaman(halaman, bagian, penomoran);
            return { halaman, bagian };
        }
        return { isi, gaya, adaCatatan, rapikan };
    }
    window.gambarWord = Object.assign(gambarWord, { TANDA });
})();

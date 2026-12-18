# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Mahasiswa (primary):** IBI Kwik Kian Gie students writing a magang (internship) report or skripsi (thesis). They come to Lulusin with two jobs: (1) get a quick, trustworthy answer to a procedural question about magang/skripsi SOP, and (2) check that their `.docx` manuscript meets the campus format standard before submitting or printing it. Mostly on a laptop (uploading `.docx`). Chatbot questions also come from phones.
- **Staf / Admin (co-equal core):** campus staff who keep the system true. They upload and archive guideline PDFs (the chatbot's knowledge base), maintain format profiles per program studi, manage accounts and sessions, and review the audit trail. This is a real, recurring job, not an afterthought.
- **Dosen:** can register and use the student-facing modules. They are not a separately designed audience.

## Product Purpose

Lulusin is the companion to the campus SIMTA system for administering magang and tugas akhir. It answers SOP questions from the official guidelines and automatically checks document formatting. It serves two goals equally: it is the artifact of an undergraduate thesis (Hans Pramudya, Teknik Informatika, NIM 51230144) and must convince the sidang examiners, and it is meant for real use by IBI KKG students and staff afterward.

Success means:
- **Fewer format revisions.** Manuscripts pass format review on the first try.
- **Fast, trusted answers.** Students get a correct SOP answer grounded in the official guideline, instead of asking staff or seniors.
- **Less staff load.** Staff field fewer repetitive procedural questions.

## Positioning

The answers and the checks come from IBI KKG's own sources, not generic AI. The chatbot retrieves from the institution's active guideline PDFs, which admins can update without a redeploy. It falls back to a local, anti-hallucination RAG answer when no LLM is available. The checker measures the actual `.docx` XML (paper size, margins in cm with ±0.05 cm tolerance, font, line spacing) against the student's program-studi format profile. It also flags non-standard words using a ~74k-lemma KBBI lexicon and checks that foreign terms are italicized.

## Operating Context

- Students work in the weeks before submission deadlines. Their workflow: write in Word, upload the `.docx`, read the findings, fix them, re-check. They ask the chatbot in between.
- The chatbot keeps the last 6 messages as conversation context, so follow-up questions work. Messages per user are rate-limited. Gemini calls use retry backoff and a quota circuit breaker.
- Admin work happens at a desk. Typical tasks: publishing a new guideline edition, adjusting format profiles, offboarding graduated students in bulk.
- Login requires a `kwikkiangie.ac.id` email (subdomains allowed). Sessions are stored server-side and can be revoked.

## Capabilities and Constraints

- **Stack (incumbent):** FastAPI + Jinja2 templates + HTMX 2 (partial updates) + Tailwind CSS (built locally, `frontend/` → `app/static/css/tailwind.css`). All assets are served locally with no CDN (htmx, marked, DOMPurify). PostgreSQL 16 with a SQLite fallback.
- **Modules:** Chatbot RAG SOP (`/chatbot`), Document Quality Checker (`/checker`, with history), Dashboard (`/dashboard`), Admin (`/admin`: overview, guidelines, format profiles, users, sessions, audit).
- **Roles:** `mahasiswa`, `dosen`, `staf` (chosen at registration) and `admin` (granted only by another admin, `ADMIN_EMAIL`, or a script).
- **Terminology:** magang, skripsi / tugas akhir, naskah, pedoman, SOP, prodi, NIM, SIMTA, BAAK. Keep the existing module names unless the user renames them.
- **Known limits:** no email notifications or password reset. Image-only (scanned) PDFs are rejected (no OCR). Checker standards come from admin-managed format profiles, not parsed from the guideline PDFs.

## Brand Commitments

- **Name:** "Lulusin". Affiliation: IBI Kwik Kian Gie. "SIMTA" refers to the campus system and stays.
- **Visual identity is open.** The current navy/amber palette and the "Lu" mark are not binding.
- **Voice:** Bahasa Indonesia, friendly-formal. Standard (baku) Indonesian that is warm and helpful, like an academic assistant. Not stiff officialese, not casual slang.

## Evidence on Hand

- Guideline sources: *Pedoman Magang SI-TI 2023/2024* and *Pedoman Skripsi TI 2023/2024* (`knowledge_base/pdfs/`, 196 chunks).
- Sample documents: `sample_docs/contoh_skripsi_VALID_ibikkg.docx`, `sample_docs/contoh_skripsi_INVALID_uji.docx`.
- 64 automated tests, run on SQLite and PostgreSQL (`tests/`).
- No user testimonials, usage statistics, or adoption figures exist. Do not fabricate them.

## Product Principles

1. **Grounded over clever.** Every answer and finding traces back to an official guideline or a measurable rule. Show the source; never imply authority Lulusin doesn't have.
2. **Fix-ready findings.** A format finding should tell the student what is wrong, where, and what the standard is, so they can fix it in Word right away.
3. **Deadline-calm.** Students arrive stressed. The product should reduce anxiety with clarity and speed, never add to it.
4. **Admins keep it true.** Guideline and format management must be easy and safe, because Lulusin is only as correct as its active sources.
5. **Defensible craft.** Every surface should hold up both in front of thesis examiners and in daily student use.

## Accessibility & Inclusion

No formal standard is mandated yet. Default to WCAG 2.2 AA. Support laptop and phone widths. All UI copy is in Indonesian.

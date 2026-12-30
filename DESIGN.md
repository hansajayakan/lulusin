---
name: Lulusin
description: "Asisten magang dan skripsi IBI Kwik Kian Gie: chatbot pedoman dan pemeriksa format naskah."
colors:
  navy: "#0b1f3a"
  navy-muda: "#1a4580"
  emas: "#fbbf24"
  emas-terang: "#ffd257"
  meja: "#dbe4f0"
  meja-tua: "#c7d4e6"
  kertas: "#ffffff"
  kertas-margin: "#eef3f9"
  garis: "#b3c3d9"
  garis-isian: "#6b7f9c"
  redup: "#42546e"
  merah: "#b91c1c"
  hijau: "#17633f"
  kuning-tua: "#7a4a00"
  galat-dasar: "#fff1f1"
  pesan-dasar: "#fff7dc"
  baik-dasar: "#edf8f1"
typography:
  display:
    fontFamily: "'Schibsted Grotesk', sans-serif"
    fontSize: "clamp(30px, 3.4vw, 42px)"
    fontWeight: 800
    lineHeight: 1.12
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "'Schibsted Grotesk', sans-serif"
    fontSize: "22px"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.012em"
  body:
    fontFamily: "'Schibsted Grotesk', sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  correction:
    fontFamily: "'Schibsted Grotesk', sans-serif"
    fontSize: "18px"
    fontWeight: 750
    lineHeight: 1.3
  label:
    fontFamily: "'Schibsted Grotesk', sans-serif"
    fontSize: "15px"
    fontWeight: 650
  helper:
    fontFamily: "'Schibsted Grotesk', sans-serif"
    fontSize: "14px"
    fontWeight: 400
  manuscript:
    fontFamily: "Tinos, 'Times New Roman', serif"
    fontSize: "17px"
    fontWeight: 400
    lineHeight: 1.6
  brand:
    fontFamily: "Tinos, 'Times New Roman', serif"
    fontSize: "23px"
    fontWeight: 700
    lineHeight: 1
rounded:
  paper: "2px"
  control: "4px"
spacing:
  tight: "8px"
  control: "10px"
  row: "12px"
  field: "20px"
  sheet: "32px"
  section: "44px"
  column: "56px"
components:
  button:
    textColor: "{colors.navy}"
    rounded: "{rounded.control}"
    padding: "8px 18px"
    height: "44px"
  button-hover:
    backgroundColor: "{colors.meja-tua}"
  button-primary:
    backgroundColor: "{colors.emas}"
    textColor: "{colors.navy}"
    rounded: "{rounded.control}"
    padding: "8px 18px"
    height: "44px"
  button-primary-hover:
    backgroundColor: "{colors.emas-terang}"
  button-danger:
    backgroundColor: "{colors.merah}"
    textColor: "{colors.kertas}"
    rounded: "{rounded.control}"
    padding: "8px 18px"
    height: "44px"
  button-small:
    textColor: "{colors.navy}"
    rounded: "{rounded.control}"
    padding: "4px 11px"
    height: "36px"
  input:
    backgroundColor: "{colors.kertas}"
    textColor: "{colors.navy}"
    typography: "{typography.body}"
    rounded: "{rounded.control}"
    padding: "0 14px"
    height: "48px"
  nav-bar:
    backgroundColor: "{colors.navy}"
    textColor: "{colors.kertas}"
    height: "60px"
  sheet:
    backgroundColor: "{colors.kertas}"
    textColor: "{colors.navy}"
    rounded: "{rounded.paper}"
    padding: "32px"
  question:
    backgroundColor: "{colors.navy}"
    textColor: "{colors.kertas}"
    rounded: "{rounded.control}"
    padding: "11px 16px"
  correction-selected:
    backgroundColor: "{colors.emas}"
    textColor: "{colors.navy}"
---

# Design System: Lulusin

## Overview

**Creative North Star: "Naskah yang sedang dikoreksi" (the manuscript under correction)**

Lulusin looks like the moment a supervisor hands a draft back: white pages on a blue desk, wrong values struck through in red, the right value written beside them, and a gold highlighter over the part being discussed. The student's own page is the main picture in the product. It is drawn to scale from the measured document, so a margin that is 1 cm too wide looks 1 cm too wide.

This is a tool people use to finish a job, on a laptop next to Word or on a phone between classes. The page answers "what do I fix, and where?" before anything else. Text is large enough to read without effort, lists run down the page in plain rows, and every claim sits next to its evidence: a finding next to the place on the page, an answer next to the guideline page it came from.

Two looks are rejected. **The old campus portal:** cramped gray tables, tiny link-only actions, no hierarchy. **The generic AI product:** grids of identical rounded cards, gradient banners over number tiles, sparkle icons, status pills everywhere, small uppercase labels above every heading, and the chatbot staged as a magic hero.

**Key Characteristics:**
- A blue desk as the ground, with white used only for paper and form fields.
- Page figures drawn to scale from measured centimeters.
- Corrections written as strike-through plus replacement, in words the student can act on.
- Gold as highlighter, selection and the one primary action.
- Two self-hosted typefaces: a grotesk for the interface, a Times-width serif for the manuscript.
- Rows separated by hairlines instead of cards.

## Colors

Navy and gold from the institution, on a pale blue desk, with red reserved for correction.

### Primary
- **Navy** (#0b1f3a): all main text, the navigation bar, the login cover, button outlines, the student's questions in chat, the dashboard question band, and selected options in a form.
- **Navy Muda** (#1a4580): links, focus outlines, and the dashed lines and measurements that show the standard on a page figure.

### Secondary
- **Emas** (#fbbf24): the primary button, the highlight on a selected finding and its place on the page, the open source in chat, the current item's underline in the navigation, and the brand mark on navy.
- **Emas Terang** (#ffd257): hover on the primary button.

### Neutral
- **Meja** (#dbe4f0): the desk, meaning the background of every page.
- **Meja Tua** (#c7d4e6): hover on outlined buttons.
- **Kertas** (#ffffff): paper and form fields only.
- **Kertas Margin** (#eef3f9): the margin area in the live margin preview, and formula blocks on a white sheet.
- **Garis** (#b3c3d9): hairlines between rows and sections.
- **Garis Isian** (#6b7f9c): borders of fields and small buttons.
- **Redup** (#42546e): secondary text and column headings. This is the lightest text color allowed on the desk.

### Status
- **Merah** (#b91c1c): wrong values, margin differences, "Belum siap cetak", field errors and destructive actions.
- **Kuning Tua** (#7a4a00): "Tinjau dulu".
- **Hijau** (#17633f): "Lolos pemeriksaan otomatis" and active status.
- Messages use a tinted box with a border: Galat (#fff1f1), Pesan (#fff7dc), Baik (#edf8f1).

### Named Rules
**The White Is Paper Rule.** White means a sheet of paper or a field to fill in. Lists, headings, answers and tables sit directly on the desk.

**The Highlighter Rule.** Gold marks the thing being discussed or the one main action of a section. It is never text on a light background, and never a decoration.

**The Red Pen Rule.** Red means something is wrong or will be removed. Status is always written in words too, so color never carries the meaning alone.

## Typography

**Interface Font:** Schibsted Grotesk, variable 400 to 800 (fallback sans-serif)
**Manuscript Font:** Tinos 400 and 700, plus their italics for the full manuscript (fallback Times New Roman, serif)

Tinos has the same letter widths as Times New Roman, the typeface the campus guideline asks for, so excerpts on a page figure break lines the way they would in the real document. Both families are self-hosted as woff2 files in `app/static/fonts`, because the app must work without a CDN.

### Hierarchy
- **Display** (800, clamp(30px, 3.4vw, 42px), 1.12, -0.025em): one per page, the page title or the verdict.
- **Headline** (700, 22px, 1.2): section headings. 19px in the chat header on phones.
- **Correction** (500 struck, 750 replacement, 18px, 1.3): the finding itself.
- **Body** (400, 16px, 1.5): running text. Chat answers use line height 1.65 and stop at 74ch.
- **Label** (650, 15px): field labels, navigation, tabs, small explanations.
- **Helper** (400, 14px): hints under fields, column headings, footer.
- **Manuscript** (Tinos 400, 17px, 1.6): guideline quotes. On page figures the size is 0.4233 cm at page scale, which is 12 pt.
- **Brand** (Tinos 700, 23px): the word "Lulusin" in the navigation, and larger on the login cover.

### Named Rules
**The Serif Is the Manuscript Rule.** Tinos appears only on things that come from a document, plus the brand mark and the login cover, which imitates a bound thesis. Buttons, headings and labels never use it.

**The 14 Pixel Floor Rule.** Text people need to read is 14px or larger. Only measurements and excerpts drawn on a page figure may be smaller, and the same information is always given in the list beside it.

## Layout

- **Container:** 1280px, centered, with 32px gutters (16px at 760px and below).
- **Checker result:** page figure on the left (up to 570px) and the revision list on the right. The figure stays in view while the list scrolls.
- **Dashboard:** the last checked page beside what to fix first, then a full-width navy band for asking the chatbot.
- **Chat:** history column of 250px and the conversation, filling the window height. Below 1024px the history folds behind a "Riwayat" button.
- **Cara kerja:** contents list of 220px and one white article sheet of up to 760px.
- **Admin:** underlined tabs, then the list, then the form for adding an item below it.
- **Breakpoints:** 1180px, 1023px, 900px and 760px in `naskah.css`, plus the Tailwind defaults for utilities.
- **Phones:** columns stack, tables turn into labeled rows (`.susun`, `.bertumpuk`), and main controls are at least 44px high. No page scrolls sideways.
- **Rhythm:** 10 to 12px inside a row, 20px between fields, 32px inside a sheet, 44 to 56px between columns and sections.

## Elevation & Depth

The interface is flat. Only paper has a shadow, because only paper lies on the desk.

**Shadow Vocabulary**
- **Paper** (`0 1px 2px rgba(11, 31, 58, .18), 0 14px 30px -14px rgba(11, 31, 58, .4)`): page figures, forms, confirmation sheets, the Cara kerja article. Guideline quotes in chat use a slightly shorter version.
- **Binding** (`inset -22px 0 22px -20px rgba(0, 0, 0, .55)`): the spine edge of the login cover on wide screens.

### Named Rules
**The Only Paper Casts a Shadow Rule.** Buttons, menus, rows and messages have no shadow. If an element needs one to be noticed, fix its position or size instead.

## Shapes

- **Paper:** nearly square corners (0 to 2px).
- **Controls and messages:** 4px. Tailwind's larger radius names are mapped to 4px in `frontend/tailwind.config.js`, so a stray `rounded-2xl` still fits.
- **Hairlines:** 1px between rows, 3px under the current tab or menu item.
- **Dashed lines:** the standard's position on a page figure, and file drop fields.
- **Wavy red underline:** a word to check inside an excerpt.

## Components

### Buttons
Plain and firm, at least 44px high, with a 4px corner and a 1px navy outline.
- **Default:** navy text on the ground color. Hover fills with Meja Tua.
- **Primary:** gold fill with navy text. Hover goes to Emas Terang.
- **Danger:** red fill with white text, only on the confirmation page that states what will be lost.
- **Small:** 36px high (40px on phones) for table rows. The red outlined variant is for removal. A label ending in "…" opens a confirmation page.
- **Disabled:** lower contrast and a blocked pointer. A bulk action stays disabled until something is selected, then states the count.
- **Focus:** 3px Navy Muda outline, or gold on navy surfaces.

### Inputs
White, 48px high, 16px text, Garis Isian border, label above. Focus shows a 3px Navy Muda outline.
- **Error:** 2px red border and a sentence under the field that says what is accepted, plus a summary above the form. What the user typed is kept.
- **File:** dashed border with the browser's own file button restyled.

### Navigation
A flat navy bar, 60px high. The brand is gold Tinos. Links are 15px, and the current one is white with a 3px gold underline. On phones the links move to a second row. Tabs in the admin area and filters in the checker use the same idea on the desk: plain text with a 3px navy underline.

### Lists and tables
Rows on the desk with hairlines, no boxes and no zebra stripes. Status is colored text, not a pill. On phones each row becomes a small block with its column names on the left.

### Sheet
A white sheet with 32px padding and the Paper shadow. It holds a form, a confirmation or an article. Never nest one sheet inside another.

### Signature: Page figure (`partials/naskah_lembar.html`)
The page at true proportions. One centimeter on paper equals `--cm` on screen, and `--cm` follows the container width.
- **Wrong margin:** solid red line at the measured position, dashed red line at the standard, shading between them, and a label such as "4 cm" struck through above "3 cm".
- **Correct page:** dashed blue frame with blue measurements.
- **Wrong paper size:** the A4 edge as a dashed red line.
- **Excerpts:** real sentences from the document in Tinos, with questionable words underlined.
- **Text alternative:** the figure has a label that states the same measurements in words.

### Signature: Full manuscript (`static/js/naskah.js`, `static/js/naskah-word.js`)
Right after a check, the student's whole document is drawn in the browser on a darker desk (Meja Tua), beside the revision list. The document is never stored, so an older result shows the page figure and asks for the same file again.
- **Marks:** wavy red underline for words, a red bar at the left for whole paragraphs, and shading for margins on every affected page. The selected finding is gold.
- **Phones:** the manuscript stays pinned at the top (48vh) while the list scrolls below it.
- **Isolation:** the document lives in a shadow root, so its styles never mix with the interface.
- **Print:** the printed report uses the page figure instead.

### Signature: Revision list
On wide screens the list scrolls on its own next to the manuscript, with its title and filters always visible.
Each row shows the correction first, then how to fix it in Word, then a copy button when there is a replacement word. Choosing a row turns it white and highlights the matching place on the page in gold. Choosing a mark on the page selects its row.

### Signature: Guideline quote
The answer is written directly on the desk. Its sources are small buttons that name the guideline and page. Opening one turns the button gold and shows the quote as a sheet of paper in Tinos, with the page number centered at the bottom.

### Signature: Margin preview
In the admin form for a format standard, an A4 sheet redraws its margins while the numbers are typed. It is hidden when JavaScript is off.

## Do's and Don'ts

### Do:
- **Do** show the page itself when the subject is a page, drawn from measured values.
- **Do** write corrections as wrong value struck through, then right value in bold.
- **Do** put lists, answers and tables directly on the desk (#dbe4f0), and keep white for paper and fields.
- **Do** keep one gold button per section.
- **Do** write all interface text in plain Bahasa Indonesia, with decimal commas and Indonesian month names.
- **Do** name the consequence and the count on destructive actions.
- **Do** self-host every font and script.

### Don't:
- **Don't** build grids of identical rounded cards or tiles with one big number each.
- **Don't** use gradients, glass effects, sparkle or robot icons, or square icon boxes that say "AI" or "DOCX".
- **Don't** use pill badges for status or category. Write the word.
- **Don't** put a small uppercase label above a heading.
- **Don't** use gold (#fbbf24) as text on a light background.
- **Don't** use text lighter than Redup (#42546e) on the desk.
- **Don't** use Tinos for interface text.
- **Don't** give a shadow to anything that isn't paper.

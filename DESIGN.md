---
name: Lulusin
description: Asisten magang & skripsi IBI Kwik Kian Gie: chatbot pedoman dan pemeriksa format naskah.
colors:
  almamater-navy: "#0b1f3a"
  almamater-navy-mid: "#12315c"
  almamater-navy-bright: "#1a4580"
  almamater-navy-wash: "#e6eef8"
  toga-gold: "#fbbf24"
  toga-gold-soft: "#fcd34d"
  paper: "#ffffff"
  canvas: "#f8fafc"
  hairline: "#e2e8f0"
  field-border: "#cbd5e1"
  ink: "#1e293b"
  ink-strong: "#0f172a"
  ink-body: "#334155"
  ink-muted: "#64748b"
  ink-faint: "#94a3b8"
  pass: "#059669"
  pass-wash: "#d1fae5"
  caution: "#d97706"
  caution-wash: "#fef3c7"
  fail: "#dc2626"
  fail-wash: "#fee2e2"
typography:
  display:
    fontFamily: "ui-sans-serif, system-ui, sans-serif, 'Apple Color Emoji', 'Segoe UI Emoji'"
    fontSize: "1.875rem"
    fontWeight: 700
    lineHeight: 1.2
  headline:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.33
  title:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 700
    lineHeight: 1.55
  body:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.43
  label:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 600
    lineHeight: 1.33
  micro:
    fontFamily: "ui-sans-serif, system-ui, sans-serif"
    fontSize: "11px"
    fontWeight: 600
    lineHeight: 1.4
rounded:
  md: "6px"
  lg: "8px"
  xl: "12px"
  2xl: "16px"
  full: "9999px"
spacing:
  1: "4px"
  2: "8px"
  3: "12px"
  4: "16px"
  5: "20px"
  6: "24px"
  8: "32px"
components:
  button-primary:
    backgroundColor: "{colors.almamater-navy}"
    textColor: "{colors.paper}"
    typography: "{typography.body}"
    rounded: "{rounded.xl}"
    padding: "8px 16px"
  button-primary-hover:
    backgroundColor: "{colors.almamater-navy-bright}"
  button-cta-gold:
    backgroundColor: "{colors.toga-gold}"
    textColor: "{colors.almamater-navy}"
    rounded: "{rounded.xl}"
    padding: "10px 20px"
  button-cta-gold-hover:
    backgroundColor: "{colors.toga-gold-soft}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink-body}"
    rounded: "{rounded.lg}"
    padding: "6px 12px"
  button-tonal-danger:
    backgroundColor: "{colors.fail-wash}"
    textColor: "#b91c1c"
    rounded: "{rounded.lg}"
    padding: "4px 10px"
  input:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.xl}"
    padding: "8px 12px"
  card:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.2xl}"
    padding: "24px"
  stat-tile:
    backgroundColor: "{colors.paper}"
    rounded: "{rounded.2xl}"
    padding: "20px"
  chip-filter:
    backgroundColor: "#f1f5f9"
    textColor: "{colors.ink-body}"
    rounded: "{rounded.full}"
    padding: "4px 12px"
  chip-filter-active:
    backgroundColor: "{colors.almamater-navy}"
    textColor: "{colors.paper}"
  nav-bar:
    backgroundColor: "{colors.almamater-navy}"
    textColor: "{colors.paper}"
    height: "64px"
  chat-bubble-user:
    backgroundColor: "{colors.almamater-navy}"
    textColor: "{colors.paper}"
    rounded: "{rounded.2xl}"
    padding: "12px 16px"
  chat-bubble-assistant:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.2xl}"
    padding: "14px 16px"
---

# Design System: Lulusin

## Overview

**Creative North Star: "The Study Companion"**

Lulusin sits beside a student in the weeks before a submission deadline. It isn't an office window to queue at. It's a calm, competent helper that already knows the pedoman by heart. Visually that means a quiet slate canvas, white working surfaces, and one institutional color, Almamater Navy, carrying every action and every "you are here." Toga Gold is the small spark of graduation: the mark, the one big invitation to act, the admin's privileged door.

The system is an Operate-mode tool. Students and staff come to finish a job: ask an SOP question, read a format finding, publish a guideline. So density is moderate, text is compact (body at 14px, labels at 12px), and measurements are shown plainly as numbers: compliance %, margins in cm, cosine similarity. Trust comes from showing the evidence (a cited source, a ✓/✗ against the standard), not from decoration.

Two worlds are explicitly rejected. **The old campus portal:** cramped gray tables, tiny link-only actions, 2000s SIAKAD density with no hierarchy. **The generic AI-SaaS look:** purple gradients, glassmorphism, sparkle icons, the chatbot staged as a magic hero. Lulusin is grounded and institutional, never mystical.

**Key Characteristics:**
- One brand ink (Almamater Navy) for actions, active nav, user chat bubbles and headings of record.
- Toga Gold used sparingly as a highlight, never as a body or background color.
- White cards on a slate-50 canvas, hairline borders, whisper-soft shadow.
- Soft, friendly corners (12–16px) on containers and controls; pills for status and filters.
- Pass / caution / fail color triad applied to every measured result.
- System sans throughout, compact sizes, semibold labels.

## Colors

A restrained institutional palette: deep navy and slate neutrals do the work, gold signals, and the status triad speaks only about results.

### Primary
- **Almamater Navy** (#0b1f3a): the brand ink. Top navigation bar, primary buttons, active filter chips, the user's chat bubbles, headline numbers on stat tiles, and the left panel of the login card.
- **Almamater Navy Mid** (#12315c): hover state on nav links and dark-surface rows; the middle stop of the login backdrop.
- **Almamater Navy Bright** (#1a4580): hover for primary buttons, the active nav pill, focus rings (`ring-2`), link text and the assistant label in chat.
- **Almamater Navy Wash** (#e6eef8): tinted badge background for document-type tags (e.g. "Skripsi • Standar: IBI KKG").

### Secondary
- **Toga Gold** (#fbbf24): the "Lu" brand mark, the main dashboard CTA ("Buka Chatbot RAG"), and the active Admin nav pill.
- **Toga Gold Soft** (#fcd34d): hover on gold CTAs and gold text on navy surfaces (user email in nav, admin link, eyebrow labels).

### Neutral
- **Paper** (#ffffff): every card, input, chat assistant bubble and table surface.
- **Canvas** (#f8fafc): page background and inset breakdown tiles inside cards.
- **Hairline** (#e2e8f0): card borders, table borders, dividers.
- **Field Border** (#cbd5e1): input, select and secondary-button borders.
- **Ink Strong** (#0f172a) / **Ink** (#1e293b) / **Ink Body** (#334155): headings, body copy and control text, in that order of emphasis.
- **Ink Muted** (#64748b): helper text, uppercase stat labels, metadata lines. This is the lightest gray allowed for readable text on white.
- **Ink Faint** (#94a3b8): placeholder text, decorative separators, similarity scores inside citations only.

### Status
- **Pass** (#059669 on #d1fae5): score ≥ 85%, zero findings, ✓ measurements.
- **Caution** (#d97706 on #fef3c7): score 65–84%, font/spacing/typo/italic findings.
- **Fail** (#dc2626 on #fee2e2): score < 65%, layout (paper/margin) violations, ✗ measurements, destructive actions.

### Named Rules
**The One Ink Rule.** Almamater Navy is the only color that means "do this" or "you are here." Never introduce a second action color.

**The Gold Is a Medal Rule.** Toga Gold appears at most once per view as an action (the primary invitation) plus the brand mark. If two gold buttons compete, one is wrong.

**The Status Speaks Only of Results Rule.** Emerald, amber and red describe a measured outcome or a destructive consequence, never decoration or category.

## Typography

**All roles:** the platform system sans (`ui-sans-serif, system-ui, sans-serif`), meaning Segoe UI on student Windows laptops and Roboto/San Francisco on phones. It renders instantly with no webfont, which suits an offline-capable, CDN-free deployment. The voice comes from weight and size, not from the typeface.

### Hierarchy
- **Display** (700, 1.875rem, 1.2): welcome headline and big score figures (compliance % uses 800).
- **Headline** (700, 1.5rem, 1.33): page titles and stat-tile numbers in breakdown grids.
- **Title** (700, 1.125rem, 1.55): card titles, the checked document's filename.
- **Body** (400, 0.875rem / 14px, 1.43): default UI text, chat messages (rendered Markdown uses 1.65 line height), form controls. Keep running prose to ~70ch.
- **Label** (600, 0.75rem / 12px, 1.33): form labels, button text in dense rows, uppercase stat captions.
- **Micro** (600, 11px, 1.4): badges, citation chips, the "Asisten RAG IBI KKG" tag, nav subtitles. Use uppercase plus `tracking-wide` only for short tags.

**The Readable Floor Rule.** Nothing a user must read goes below 11px. 10px is reserved for the similarity pill and citation caption and should not spread.

## Layout

- **Container:** `max-w-7xl` (1280px), centered, with gutters of 16px (mobile), 24px (≥640px) and 32px (≥1024px). Page body has 32px vertical padding.
- **Breakpoints:** Tailwind defaults: sm 640px, md 768px, lg 1024px. Main nav links appear from md; user name/email from sm.
- **Grids:** stat tiles go 1 → 2 (sm) → 4 (lg) columns with 16px gaps. Module/history cards go 1 → 2 (lg) with 24px gaps. Checker breakdown tiles go 2 → 4 with 12px gaps.
- **Spacing rhythm:** a 4px base, mostly 8 / 12 / 16 / 20 / 24. Card padding is 24px (stat tiles 20px, inset tiles 14px). List rows use 12px vertical padding with slate-100 dividers.
- **Density:** moderate and task-first. Laptop is the primary scene (uploading `.docx`). The chatbot must stay comfortable at phone width (bubbles cap at 82–88% width).

## Elevation & Depth

The system is mostly flat, with tonal layering: canvas → white card → slate-50 inset tile. Depth comes from the hairline border, and a whisper of shadow only confirms the card edge.

**Shadow Vocabulary**
- **Whisper** (`0 1px 2px 0 rgb(0 0 0 / 0.05)`, `shadow-sm`): every card, stat tile and chat bubble.
- **Lift** (`0 4px 6px -1px rgb(0 0 0 / 0.1), 0 2px 4px -2px rgb(0 0 0 / 0.1)`, `shadow-md`): the sticky top nav only.
- **Raised** (`0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1)`, `shadow-lg`): the dashboard welcome banner.
- **Floating** (`0 25px 50px -12px rgb(0 0 0 / 0.25)`, `shadow-2xl`): the login card over its navy backdrop. Use it nowhere else.

**The Border Before Shadow Rule.** Separate surfaces with the Hairline border first. Add shadow beyond Whisper only for elements that truly float over content (sticky nav, login card).

## Shapes

- **Containers:** 16px radius (`rounded-2xl`) for cards, banners, the login card and chat bubbles. Chat bubbles cut the corner nearest the speaker to 2px (`rounded-tr-sm` user, `rounded-tl-sm` assistant) as a speech tail.
- **Controls:** 12px (`rounded-xl`) for inputs, selects and primary buttons. 8px (`rounded-lg`) for compact row actions, the brand mark and nav pills.
- **Small tags:** 6px (`rounded-md`) for citation chips.
- **Pills:** full radius for status badges, score pills and filter chips.
- **Borders:** 1px solid throughout. A 2px bottom border marks the active auth tab. Dashed 2px borders mark file drop zones.

## Components

### Buttons
Calm and decisive: solid navy for the main action, quiet outlines for secondary ones, and tonal washes for row-level verbs.
- **Primary:** Almamater Navy fill, white 14px semibold text, 12px radius, 8×16px padding (full-width variant uses 10px vertical). Hover goes to Almamater Navy Bright with a `transition` on colors.
- **Gold CTA:** Toga Gold fill, navy semibold text, 10×20px, 12px radius, Whisper shadow. Hover goes to Toga Gold Soft. Use one per view, on navy surfaces.
- **Ghost on navy:** white/15 fill, white/25 border, white text. Hover goes to white/25. This is the secondary companion to the Gold CTA.
- **Secondary:** white fill, Field Border outline, Ink Body text, 8px radius, 6×12px, 12px text. Hover goes to canvas fill.
- **Tonal row actions:** washed status background with deep status text (red-100/red-700 delete, amber-100/amber-800 archive or deactivate, emerald-100/emerald-800 activate, blue-100/blue-800 role), 8px radius, 4×10px. Hover deepens the wash one step.
- **Destructive confirm:** solid red-600, white text. Hover goes to red-700.
- **Disabled:** reduce opacity and block the pointer. No dedicated disabled color exists yet.

### Inputs
- White fill, 1px Field Border, 12px radius, 8×12px padding, 14px text. Focus shows a 2px Almamater Navy Bright ring. Labels sit above in Label style (12px semibold, Ink Body).
- Errors and alerts render as a tinted alert block above the form (`partials/auth_alert.html`), not inline per field.

### Cards and stat tiles
- **Card:** Paper, Hairline border, 16px radius, Whisper shadow, 24px padding. The header row pairs a bold title with a navy "→" text link on the right.
- **Stat tile:** 20px padding. Uppercase 12px Ink Muted caption, then a 30px bold number (navy by default, status color when it measures compliance), then a 12px Ink Muted footnote.
- **Inset breakdown tile:** canvas fill, Hairline border, 12px radius, 14px padding, inside a card.

### Navigation
- Sticky navy bar, 64px high, Lift shadow. Gold "Lu" square mark, "Lulusin" wordmark in bold with an 11px slate-300 subtitle.
- Links are 14px medium pills with 8px radius. Active state is Almamater Navy Bright fill. Hover is Navy Mid. The Admin link is gold text, becoming a gold pill with navy text when active.

### Chips and badges
- **Filter chip:** slate-100 pill, 12px medium text. Active state is a navy pill with white semibold text.
- **Score pill:** status wash plus deep status text, bold 12px, full radius.
- **Citation chip:** slate-100, Hairline border, 6px radius, 11px. Bold source name, then "• Hal. N", then a faint similarity score.

### Signature: Chat thread
- **User bubble:** Almamater Navy, white text, right-aligned, 82% max width, speech-tail corner top-right.
- **Assistant bubble:** Paper with Hairline border, left-aligned, 88% max width. Header row has the uppercase "Asisten RAG IBI KKG" micro label and an emerald similarity pill. The body is rendered Markdown (`.md-rendered`: 1.65 line height, navy h3/h4 at 0.92rem, bordered tables). Ends with "Sumber Pedoman Terverifikasi" citation chips above a slate-100 divider.

### Signature: Compliance report
- Header pairs the filename and document-type badge with stacked Unduh CSV / Cetak Laporan actions. Below it, one tinted status box states the verdict: Belum siap cetak (red: any layout, font or spacing finding), Tinjau dulu (amber: only language findings, or an incomplete check), Lolos pemeriksaan otomatis (emerald). The score is secondary, uncolored, and explained in a disclosure. The report always lists what the system does not check.
- Below sit four inset breakdown tiles (layout, font & spacing, KBBI typo, foreign-term italics) and a measurement table. Each cell shows the measured value in cm with ✓ (emerald) or ✗ (red, bold) against the standard printed in the header.
- The report is print-ready: `.no-print` hides nav and actions, and the canvas turns white.

## Do's and Don'ts

### Do:
- **Do** use Almamater Navy (#0b1f3a) for every primary action, active state and the user's voice in chat.
- **Do** show the evidence next to every claim: cited pedoman page for answers, measured value plus standard for format findings.
- **Do** color measured results with the triad only: Pass ≥ 85%, Caution 65–84%, Fail < 65%.
- **Do** build surfaces as white cards (16px radius, #e2e8f0 hairline, Whisper shadow) on the #f8fafc canvas.
- **Do** keep UI copy in friendly-formal Bahasa Indonesia, and keep text at or above 11px.

### Don't:
- **Don't** drift toward the old campus portal: no cramped gray tables without hierarchy, no link-only actions, no tiny gray text below Ink Muted (#64748b).
- **Don't** drift toward the generic AI-SaaS look: no purple gradients, glassmorphism, sparkle/magic icons, or chatbot-as-hero theatrics.
- **Don't** use Toga Gold (#fbbf24) for body text, large backgrounds, or more than one competing action per view.
- **Don't** use emerald/amber/red as decoration or for categories.
- **Don't** add shadows heavier than Whisper to in-flow cards. Floating (`shadow-2xl`) belongs to the login card alone.

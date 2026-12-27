# ADR-002: Persian PDF Engine Benchmark Plan (Typst vs. WebView2)

- **Status:** Open — Benchmark Pending Execution on Windows
- **Selection Rule:** **No PDF engine is locked in** until both candidates are rendered and scored against the exact fixture in `tests/pdf_benchmark/fixture_data.json` on Windows 10/11.

## Candidates

1. **Typst (bundled offline CLI binary)**
   - Pros: Fast native rendering, crisp vector output (SVG nesting layout), deterministic layout, small self-contained binary, strong HarfBuzz/BiDi shaping in modern releases.
   - Risks to verify: Mixed Persian/English BiDi punctuation edge cases, multi-page RTL table column order, copy/paste Unicode order in Acrobat/Chrome/Edge, font subsetting without system Vazirmatn.
2. **WebView2 HTML/CSS Print-to-PDF**
   - Pros: Uses same Chromium/HarfBuzz engine as the desktop UI, mature CSS `dir="rtl"` and `@media print` table pagination, exact visual parity with UI.
   - Risks to verify: Silent headless print support inside Tauri v2 WebView2, header/footer margin consistency, crisp SVG vector preservation at 400% zoom, hidden-window overhead.

## Mandatory Test Fixture (`tests/pdf_benchmark/`)

- Connected Persian prose with inline English tokens (`Ruida RD6332`, `MDF 3mm`, `DXF`, `120W`, `RDWorks V8`).
- Mixed numerals in the same row/sentence: Persian digits (`۱۴۰۵/۱۰/۰۶`, `۳ ورق`, `۲,۴۵۰,۰۰۰ تومان`) beside Latin engineering dimensions (`900 × 600 mm`, `22.5 mm/s`, `55%`, `0.15 mm`).
- Multi-page RTL table with repeating header rows, wrapped Persian descriptions, borders, and right-aligned currency columns (Toman primary + Rial secondary).
- Embedded vector nesting diagram (`900 × 600 mm` scaled outline, part IDs, spacing/kerf legend).

## Pass / Fail Scoring Matrix

| Criterion | Threshold | Typst | WebView2 |
|---|---|---|---|
| Persian glyph shaping | 0 disconnected / reversed characters | PENDING | PENDING |
| Mixed BiDi order | Natural reading order for English tokens, units, parentheses | PENDING | PENDING |
| Copy/paste Unicode order | Valid logical text extracted in Acrobat, Chrome & Edge | PENDING | PENDING |
| Offline font portability | Identical render on PC without Vazirmatn installed | PENDING | PENDING |
| Vector sharpness | Crisp strokes at 400% zoom (no rasterization) | PENDING | PENDING |
| Generation latency | < 2.0 s for 5-page fixture | PENDING | PENDING |
| Packaging & license | Offline bundle size & license compatible with commercial desktop app | PENDING | PENDING |

## Current Status

Fixture and templates (`fixture_data.json`, `typst_template.typ`, `html_template.html`) are committed in Phase 0. Execution requires a Windows machine with Typst / WebView2 and PDF inspection tools.

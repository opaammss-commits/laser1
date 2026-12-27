// ADR-002 Typst Persian RTL PDF Benchmark Template (Run on Windows with bundled Vazirmatn).
// Usage: typst compile tests/pdf_benchmark/typst_template.typ tests/pdf_benchmark/out/typst_sample.pdf
#let data = json("fixture_data.json")

#set page(paper: "a4", margin: 18mm)
#set text(font: ("Vazirmatn", "JetBrains Mono"), lang: "fa", region: "IR", dir: rtl, size: 10pt)

#heading(level: 1)[#data.title]
#text(size: 8.5pt, fill: rgb("#475569"))[تاریخ: #data.date_jalali · دستگاه: #ltr(data.machine) · میز: #ltr(data.bed_mm)]

#v(8pt)
#data.prose
#v(10pt)

#table(
  columns: (auto, 2.2fr, 1.1fr, 0.9fr, 0.6fr, 0.5fr, 1.1fr),
  stroke: 0.5pt + rgb("#cbd5e1"),
  align: (center, right, center, center, center, center, left),
  table.header(
    [*کد*], [*شرح عملیات*], [*ابعاد*], [*سرعت*], [*توان*], [*تعداد*], [*مبلغ (تومان)*]
  ),
  ..data.rows.map(r => (
    ltr(r.code),
    r.desc,
    ltr(r.dims),
    ltr(r.speed),
    ltr(r.power),
    r.qty,
    r.price_toman,
  )).flatten()
)

#v(8pt)
*جمع آزمایشی:* #data.total_toman (#data.total_rial)

#v(14pt)
#text(weight: "bold")[نمونه دیاگرام برداری میز 900 × 600 mm]
#v(4pt)
#rect(width: 140mm, height: 93.3mm, stroke: 0.8pt + rgb("#334155"))[
  #place(top + left, dx: 6mm, dy: 6mm, rect(width: 65mm, height: 43mm, stroke: 0.7pt + rgb("#ea580c"))[#align(center + horizon)[#ltr("L-01 · 420×280 mm")]])
  #place(top + left, dx: 76mm, dy: 6mm, rect(width: 35mm, height: 35mm, stroke: 0.7pt + rgb("#0284c7"))[#align(center + horizon)[#ltr("L-03")]])
]

#v(10pt)
#text(size: 8pt, fill: rgb("#64748b"))[#data.note]

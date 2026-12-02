# Conversion internals, tuning, and troubleshooting

Background on how `pdf_to_markdown.py` and `render_page.py` work, the heuristics
they use, and how to handle awkward PDFs.

## Contents

- Conversion pipeline
- Caption detection heuristic
- Image and scanned-page detection
- Tunable constants
- Choosing a render DPI
- Scanned PDFs and OCR
- Rendering with Playwright (alternative)
- Troubleshooting

## Conversion pipeline

1. Open the PDF with PyMuPDF.
2. Extract per-page Markdown with `pymupdf4llm.to_markdown(doc, page_chunks=True,
   write_images=False, embed_images=False)`. With image writing off, pymupdf4llm
   leaves an inline marker (`**==> picture [W x H] intentionally omitted <==**`)
   at each image or vector-graphic position instead of saving files.
3. Rewrite each marker into a page-aware placeholder token `[[fig:p<page>:<n>]]`
   and attach the nearest caption — on the same line, the line below, or the line
   above — skipping blank lines and pymupdf4llm "picture text" fences in between.
4. Detect orphan captions (a "Figure …" line with no adjacent marker) and tag
   them inline so vector charts are still discoverable.
5. Detect scanned / image-only pages and prepend a render-to-read note.
6. Build the figure index, YAML front matter, and `manifest.json`; copy the
   original PDF into the workspace; write everything out.

Without `pymupdf4llm`, step 2 falls back to `page.get_text("text")` (plain text,
no structure or inline markers); placeholders then come only from caption and
scanned-page detection.

## Caption detection heuristic

A line is treated as a visual caption when, after stripping leading Markdown
markup, it **starts** with a label such as `Figure`, `Fig`, `Chart`, `Diagram`,
`Graph`, `Plot`, `Illustration`, `Image`, `Photo`, `Plate`, `Exhibit`, `Scheme`,
or `Map`, followed by an index (`3`, `3.2`, `A1`, `12-4`). Requiring the label at
the line start avoids matching inline references like "as shown in Figure 3".
`Table` is intentionally excluded because table content is already captured as
Markdown text and needs no page render. Captions are trimmed to 240 characters.

## Image and scanned-page detection

- Raster images are read via `page.get_image_info()`. Images smaller than
  `MIN_IMAGE_SIDE_PT` on a side are ignored (bullets, rules, icons, logo glyphs).
- A page is flagged **scanned / image-only** when its extractable text is shorter
  than `SCANNED_TEXT_CHARS` *and* a single image covers at least
  `SCANNED_IMAGE_AREA_FRAC` of the page area.
- Vector graphics (charts drawn with lines/shapes) are not raster images;
  pymupdf4llm's inline markers and caption detection are what make them
  discoverable.

## Tunable constants

Defined at the top of `scripts/pdf_to_markdown.py`, each with a comment
explaining the value:

| Constant | Default | Effect |
| --- | --- | --- |
| `MIN_IMAGE_SIDE_PT` | 40.0 | Smallest raster image (points/side) that counts. |
| `SCANNED_TEXT_CHARS` | 80 | Below this text length a page may be "scanned". |
| `SCANNED_IMAGE_AREA_FRAC` | 0.55 | Page-area fraction one image must cover. |
| `MAX_CAPTION_CHARS` | 240 | Caption truncation length. |
| `VISUAL_CAPTION_LABELS` | see code | Caption keywords recognised. |

Adjust these if a specific document over- or under-detects visuals (e.g. add a
domain label like `Listing` to `VISUAL_CAPTION_LABELS`).

## Choosing a render DPI

`render_page.py` defaults to **150 DPI** — crisp enough to read body text while
keeping PNGs small. Guidance:

- **100** — quick glance at layout; smallest file.
- **150** — default; good for most reading.
- **220–300** — dense fine print, small chart labels, or footnotes.

DPI maps to a zoom of `dpi/72`. Rendered pages are cached as
`pages/page-<n>@<dpi>dpi.png` and reused unless `--force` is passed, so different
DPIs coexist.

## Scanned PDFs and OCR

This skill reads scanned pages by **rendering them and letting vision read the
image** — no OCR step is required for a model with image input. If machine-
readable text is needed instead (search, copy-paste, indexing), OCR the PDF
first, then convert the OCR'd PDF:

```bash
ocrmypdf input.pdf input.ocr.pdf      # adds a text layer (pip install ocrmypdf; needs Tesseract)
python scripts/pdf_to_markdown.py input.ocr.pdf
```

## Rendering with Playwright (alternative)

PyMuPDF rendering is the default because it is deterministic, fast, and needs no
browser. If a true browser-viewer rendering is specifically required, open the
PDF in Chromium at a given page and screenshot it:

```python
# pip install playwright && playwright install chromium
from playwright.sync_api import sync_playwright
from pathlib import Path

pdf = Path("report/report.pdf").resolve()
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.goto(f"file://{pdf.as_posix()}#page=4")   # 1-based page anchor
    page.wait_for_timeout(1500)                    # let the PDF viewer paint
    page.screenshot(path="report/pages/page-004.png", full_page=True)
    browser.close()
```

This is heavier (browser dependency, slower, less predictable) and is not needed
for normal use; prefer `render_page.py`.

## Troubleshooting

- **`ModuleNotFoundError: pymupdf4llm` / `pymupdf`** — `pip install -r requirements.txt`.
- **"workspace already exists"** — read the existing `.md`, or pass `--force` to
  rebuild, or `--out-dir` to write elsewhere.
- **Password-protected PDF** — both scripts stop with a clear message; decrypt
  first (e.g. `qpdf --decrypt --password=PW in.pdf out.pdf`) then convert.
- **Huge PDF (hundreds of pages)** — conversion is still one pass; the cost is in
  reading. Lean on the figure index and render pages selectively.
- **Garbled text / wrong reading order** — the layout is complex; render the
  affected pages and read them as images instead of trusting the Markdown.
- **A figure was missed** — its caption may use an unusual label; add it to
  `VISUAL_CAPTION_LABELS`, or just render the page.

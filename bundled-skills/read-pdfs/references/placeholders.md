# Placeholder format reference

How visuals are represented in the Markdown produced by `pdf_to_markdown.py`, and
how to find and act on them.

## Contents

- Why placeholders
- The placeholder token
- Inline placeholders (images & figures)
- Inline placeholders (scanned / image-only pages)
- The figure & image index
- The YAML front matter
- Finding placeholders (grep)
- From placeholder to page render
- manifest.json

## Why placeholders

Images, figures, charts, diagrams, and photos are the most token-expensive part
of a PDF and are rarely all needed at once. Instead of embedding them, the
converter leaves a small marker at each visual's position recording its page
number. The page is rendered to an image only when its pixels are actually
needed. Text, headings, and tables are kept inline as Markdown because they are
cheap and usually answer the question on their own.

## The placeholder token

Every placeholder contains a token of the form:

```
[[fig:p<page>:<n>]]
```

- `<page>` — 1-based page number, matching `## Page N` headings and the
  `render_page.py` page argument.
- `<n>` — index of the visual within that page (1, 2, 3, …).

The page number is the only thing needed to view the visual: render that page.

## Inline placeholders (images & figures)

At the position where pymupdf4llm detected an image or vector graphic, the line
reads:

```
🖼 [[fig:p4:1]] — image (~300×180) not shown; render page 4 to view.
```

The dimensions (`~300×180`) are the visual's approximate size in PDF points and
are only a hint. The caption, when present, normally appears on the following
line and is also listed in the figure index, for example:

```
🖼 [[fig:p4:1]] — image (~300×180) not shown; render page 4 to view.

Figure 3: Quarterly revenue growth by region.
```

A figure that has a caption but no detected image marker (common for vector
charts) is tagged inline on its caption line instead:

```
Figure 3: Quarterly revenue growth.  `[[fig:p4:2]]` _(render page 4 to view)_
```

## Inline placeholders (scanned / image-only pages)

A page with very little extractable text but a large page-covering image is
flagged as scanned. Its body begins with:

```
⚠ [[fig:p3:1]] — scanned / image-only page; render page 3 to read.
```

Treat these pages as images: render and read them. The Markdown text for such a
page will be sparse or empty.

The same `⚠` marker is also used for a different case: an image-bearing page that
produced no inline marker and no caption. Its wording differs slightly:

```
⚠ [[fig:p5:1]] — image(s) on this page without a caption; render page 5 to view.
```

In both cases the action is the same — render the page.

## The figure & image index

Near the top of the `.md`, after the "How to view a visual" section, a table
lists every placeholder in the document:

```
## Figure & image index

| Placeholder | Page | Caption / note |
| --- | --- | --- |
| `[[fig:p1:1]]` | 1 | Figure 1: Quarterly revenue growth by region. |
| `[[fig:p2:1]]` | 2 | Figure 2: System architecture diagram. |
| `[[fig:p3:1]]` | 3 | scanned / image-only page |
```

Use it to answer "which page has the X figure?" without scanning the body, and
to pick the page to render.

## The YAML front matter

The file starts with machine-readable metadata describing the extract versus the
original PDF:

```yaml
---
source_pdf: "report.pdf"
source_sha256: "…"          # integrity check against the copied original
source_bytes: 440993
pages: 12
figures_total: 7            # number of placeholders
raster_images_total: 9      # raster images detected (scan/coverage heuristic)
tables_total: 3
scanned_pages: 1
generated_with: "pymupdf4llm X.Y.Z, pymupdf X.Y.Z"
default_render_dpi: 150
render_command: "python \"…/render_page.py\" \"…/report\" <page>"
---
```

`render_command` is ready to copy: replace `<page>` with the page number to render.

## Finding placeholders (grep)

- All visuals on a page: `grep "\[\[fig:p4:" report.md`
- Every visual in the document: `grep -o "\[\[fig:p[0-9]*:[0-9]*\]\]" report.md`
- Scanned pages: `grep "scanned / image-only" report.md`

Or just read the figure index table.

## From placeholder to page render

1. Find the placeholder (inline or in the index) and read `<page>` from the token.
2. Render the page (see the `render_command` in the front matter):
   `python /path/to/read-pdfs/scripts/render_page.py "/path/to/report" 4`
3. Read the printed PNG path to view the page.
4. If unreadable, re-render at a higher DPI (see conversion-internals.md →
   "Choosing a render DPI").

## manifest.json

`manifest.json` in the workspace holds the same metadata as the front matter
plus a per-page `visuals_index` (page → placeholders with kind and caption).
Read it when programmatic access to the structure is more convenient than
parsing the Markdown.

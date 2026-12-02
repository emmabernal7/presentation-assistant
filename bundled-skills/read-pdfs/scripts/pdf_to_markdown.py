#!/usr/bin/env python3
"""Convert a PDF into an LLM-friendly Markdown workspace.

This is the ingestion half of the `read-pdfs` skill. It turns an arbitrary PDF
into a self-contained *workspace folder* so that Claude can read the document's
text cheaply (as Markdown) and only "look at" a page image when a figure, chart,
photo, or diagram actually needs to be seen.

For ``report.pdf`` it creates::

    <out-dir>/report/
    ├── report.pdf        # the original (copied in, so the workspace is portable)
    ├── report.md         # Markdown text + YAML front matter + image PLACEHOLDERS
    └── manifest.json     # structured "what's in the .md vs the original" record

Images are NOT extracted. Each visual (raster picture OR vector graphic) is
replaced, at its position in the text, by a compact, greppable placeholder that
records its page number, e.g.::

    🖼 [[fig:p4:1]] — image (~300×180) not shown; render page 4 to view.

A "Figure & image index" near the top maps every placeholder to its page and
caption. When the actual pixels are needed, render just that page with
``scripts/render_page.py`` (the exact command is written into the front matter).
This is what keeps token cost proportional to *what you look at* rather than to
the size of the PDF.

Usage::

    python scripts/pdf_to_markdown.py <input.pdf> [--out-dir DIR] [--move]
                                      [--force] [--dpi N]

Dependencies: ``pymupdf4llm`` (preferred, gives structured Markdown) and
``pymupdf``. Install with ``pip install -r requirements.txt``. If ``pymupdf4llm``
is missing the script still works using a plain-text fallback and says so.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

# --- PyMuPDF import (the package can be imported as either name) -------------
try:
    import pymupdf as fitz  # canonical import name since PyMuPDF 1.24.3
except ImportError:  # pragma: no cover - older installs only expose `fitz`
    try:
        import fitz
    except ImportError:
        sys.exit(
            "ERROR: PyMuPDF is required but not installed.\n"
            "Install the skill dependencies:  pip install -r requirements.txt\n"
            "(or:  pip install pymupdf pymupdf4llm)"
        )

# pymupdf4llm is preferred for high-quality Markdown (headings, tables, reading
# order) and for marking image/vector-graphic positions inline. It is optional:
# without it we fall back to plain text extraction.
try:
    import pymupdf4llm

    _HAVE_PYMUPDF4LLM = True
except ImportError:
    pymupdf4llm = None
    _HAVE_PYMUPDF4LLM = False


# --- Tunable constants (documented so values are never "voodoo") -------------

# Minimum on-page footprint, in PDF points (1 pt = 1/72 inch), for a raster
# image to count toward "scanned page" detection. Smaller images are bullets,
# rules, logo glyphs, or icons. 40 pt ~= 0.55 inch on a side.
MIN_IMAGE_SIDE_PT = 40.0

# A page is flagged "scanned / image-only" when it has very little extractable
# text but an image covering most of the page; such pages must be rendered to be
# read at all. 80 chars ~= one short sentence.
SCANNED_TEXT_CHARS = 80
SCANNED_IMAGE_AREA_FRAC = 0.55  # one image must cover >=55% of the page

# Captions are detected at the START of a (de-marked-up) text line. These labels
# denote a *visual* worth rendering. "Table" is excluded: table content is
# captured as Markdown text already, so it needs no page render.
VISUAL_CAPTION_LABELS = (
    "Figure", "Fig", "Chart", "Diagram", "Graph", "Plot",
    "Illustration", "Image", "Photo", "Photograph", "Plate",
    "Exhibit", "Scheme", "Map",
)
_CAPTION_RE = re.compile(
    r"^(" + "|".join(VISUAL_CAPTION_LABELS) + r")\b\.?\s*"
    r"([A-Za-z]?[-.\d]*\d)"        # an index like 3, 3.2, A1, 12-4
    r"\s*[:.—\-)]?\s*(.*)$",
    re.IGNORECASE,
)
MAX_CAPTION_CHARS = 240  # avoid swallowing a whole paragraph as a "caption"

# pymupdf4llm marks omitted visuals inline, e.g.
#   **==> picture [300 x 180] intentionally omitted <==**
# We rewrite these into our own page-aware placeholder tokens. Matching loosely
# (any "... intentionally omitted ...") keeps this working if the label wording
# changes between versions.
_MARKER_RE = re.compile(
    r"\*{0,2}\s*==>\s*(?P<kind>[A-Za-z ]+?)\s*"
    r"(?:\[\s*(?P<w>\d+)\s*[x×]\s*(?P<h>\d+)\s*\]\s*)?"
    r"intentionally omitted\s*<==\s*\*{0,2}",
    re.IGNORECASE,
)


def sha256_of(path: Path) -> str:
    """Return the SHA-256 hex digest of a file, read in chunks."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def pymupdf_version() -> str:
    return getattr(fitz, "__version__", None) or getattr(fitz, "VersionBind", "unknown")


def match_caption(line: str) -> str | None:
    """Return a cleaned caption if ``line`` begins with a visual caption label."""
    stripped = line.strip().lstrip("#*_>` \t")
    m = _CAPTION_RE.match(stripped)
    if not m:
        return None
    label = m.group(1).capitalize()
    caption = f"{label} {m.group(2)}"
    rest = re.sub(r"[*_`]{2,}", "", m.group(3)).strip().strip("*_` ")
    if rest:
        caption += f": {rest}"
    return caption[:MAX_CAPTION_CHARS].rstrip()


def detect_images(page) -> list[dict]:
    """Significant raster images on a page (used for scanned-page detection)."""
    page_area = abs(page.rect.width * page.rect.height) or 1.0
    images: list[dict] = []
    try:
        infos = page.get_image_info(xrefs=False)
    except Exception:
        infos = []
    for info in infos:
        bbox = fitz.Rect(info.get("bbox", (0, 0, 0, 0)))
        if bbox.width < MIN_IMAGE_SIDE_PT or bbox.height < MIN_IMAGE_SIDE_PT:
            continue
        images.append({
            "w_px": int(info.get("width", 0)),
            "h_px": int(info.get("height", 0)),
            "area_frac": round(abs(bbox.width * bbox.height) / page_area, 3),
        })
    return images


def page_markdown_pymupdf4llm(doc) -> list[str]:
    """Per-page Markdown text via pymupdf4llm (images marked inline, not saved)."""
    chunks = pymupdf4llm.to_markdown(
        doc,
        page_chunks=True,
        write_images=False,   # keep placeholders; do not dump image files
        embed_images=False,   # never inline base64 (would explode token cost)
        show_progress=False,  # keep stdout clean (caller parses our JSON)
    )
    return [str(chunk.get("text", "")) for chunk in chunks]


def page_markdown_basic(doc) -> list[str]:
    """Fallback: plain text per page when pymupdf4llm is unavailable."""
    return [page.get_text("text") or "" for page in doc]


def _is_skip_line(line: str) -> bool:
    """Lines to skip when hunting for a figure's caption near its marker."""
    s = line.strip()
    if not s:
        return True
    low = s.lower()
    if "intentionally omitted" in low or "picture text" in low:
        return True  # other image markers / pymupdf4llm picture-text fences
    return set(s) <= set("-—_*= ")  # horizontal rule / separator


def process_page(page_no: int, raw_md: str, scanned: bool, has_images: bool):
    """Rewrite inline image markers into placeholders and collect index entries.

    Returns ``(markdown_text, entries)`` where each entry describes a placeholder
    for the document-level figure index and the manifest.
    """
    # Scanned / image-only pages are handled wholesale: one placeholder, the
    # documented warning, and whatever sparse text survives (markers stripped).
    if scanned:
        token = f"[[fig:p{page_no}:1]]"
        note = (f"⚠ {token} — scanned / image-only page; "
                f"render page {page_no} to read.")
        body = _MARKER_RE.sub("", raw_md).strip()
        text = (note + ("\n\n" + body if body else "")).strip()
        return text, [{"token": token, "page": page_no, "kind": "scanned-page",
                       "dims": None, "caption": None}]

    lines = raw_md.splitlines()
    caption_at = {i: c for i, c in enumerate(match_caption(ln) or "" for ln in lines) if c}
    used: set[int] = set()

    def find_caption(center: int, step: int):
        """Nearest caption line in one direction, skipping fences, blank lines,
        and any pymupdf4llm 'picture text' block sitting between the marker and
        its caption (its boundary lines toggle the skip in either direction)."""
        i = center + step
        in_block = False
        while 0 <= i < len(lines):
            low = lines[i].strip().lower()
            if "picture text" in low or "image text" in low:
                in_block = not in_block  # enter/leave the picture-text block
                i += step
                continue
            if in_block or _is_skip_line(lines[i]):
                i += step
                continue
            return i if (i in caption_at and i not in used) else None
        return None

    out: list[str] = []
    entries: list[dict] = []
    k = 0

    for idx, ln in enumerate(lines):
        m = _MARKER_RE.search(ln)
        if not m:
            out.append(ln.rstrip())
            continue
        k += 1
        token = f"[[fig:p{page_no}:{k}]]"
        dims = f"~{m.group('w')}×{m.group('h')}" if m.group("w") else "size unknown"
        # Preserve any non-marker text sharing the line (sometimes the caption).
        extra = (ln[:m.start()] + " " + ln[m.end():]).strip()
        # Caption: prefer the same line, then the line below, then the line above.
        cap = match_caption(extra)
        if not cap:
            cap_idx = find_caption(idx, +1)
            if cap_idx is None:
                cap_idx = find_caption(idx, -1)
            if cap_idx is not None:
                cap = caption_at[cap_idx]
                used.add(cap_idx)
        placeholder = (f"\U0001F5BC {token} — image ({dims}) not shown; "
                       f"render page {page_no} to view.")
        out.append(f"{placeholder}  {extra}".rstrip())
        entries.append({"token": token, "page": page_no, "kind": "image",
                        "dims": dims, "caption": cap})

    # Orphan captions: a figure caption with no associated marker (e.g. a vector
    # chart pymupdf4llm did not flag). Tag it inline and index it.
    for idx, caption in caption_at.items():
        if idx in used:
            continue
        k += 1
        token = f"[[fig:p{page_no}:{k}]]"
        out[idx] = f"{out[idx]}  `{token}` _(render page {page_no} to view)_"
        entries.append({"token": token, "page": page_no, "kind": "caption",
                        "dims": None, "caption": caption})

    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()

    # An image-bearing page that produced no marker and no caption still needs a
    # discoverable placeholder.
    if not entries and has_images:
        token = f"[[fig:p{page_no}:1]]"
        note = (f"⚠ {token} — image(s) on this page without a caption; "
                f"render page {page_no} to view.")
        text = (note + "\n\n" + text).strip()
        entries.append({"token": token, "page": page_no, "kind": "image",
                        "dims": None, "caption": None})

    return text, entries


def yaml_escape(value: str) -> str:
    """Quote a scalar for safe single-line YAML."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def count_table_rule_rows(md: str) -> int:
    """Count Markdown table header-separator rows (a proxy for #tables)."""
    return sum(
        1 for ln in md.splitlines()
        if ln.strip().startswith("|") and ln.count("|") >= 2
        and set(ln.replace("|", "").strip()) <= set("-: ")
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert a PDF into a Markdown workspace with image placeholders."
    )
    parser.add_argument("pdf", help="Path to the input PDF file.")
    parser.add_argument("--out-dir",
                        help="Parent directory for the workspace folder "
                             "(default: the PDF's own directory).")
    parser.add_argument("--move", action="store_true",
                        help="Move the original PDF into the workspace instead of copying.")
    parser.add_argument("--force", action="store_true",
                        help="Overwrite an existing workspace folder.")
    parser.add_argument("--dpi", type=int, default=150,
                        help="Default render DPI recorded in the front matter (default: 150).")
    args = parser.parse_args()

    pdf_path = Path(args.pdf).expanduser().resolve()
    if not pdf_path.is_file():
        sys.exit(f"ERROR: not a file: {pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        sys.exit(f"ERROR: not a .pdf file: {pdf_path}")

    out_parent = Path(args.out_dir).expanduser().resolve() if args.out_dir else pdf_path.parent
    stem = pdf_path.stem
    workspace = out_parent / stem
    if workspace.exists() and not args.force:
        sys.exit(
            f"ERROR: workspace already exists: {workspace}\n"
            f"Use --force to overwrite, or --out-dir to choose another location."
        )

    # --- open + read (the document is fully read, then CLOSED before we touch
    #     the file on disk, so --move does not fail on a held handle) ----------
    try:
        doc = fitz.open(pdf_path)
    except Exception as exc:
        sys.exit(f"ERROR: could not open PDF: {exc}")
    if doc.needs_pass:
        doc.close()
        sys.exit("ERROR: PDF is password-protected; decrypt it before converting.")

    n_pages = doc.page_count
    if n_pages == 0:
        doc.close()
        sys.exit("ERROR: PDF has no pages (empty or corrupt).")

    degraded = False
    if _HAVE_PYMUPDF4LLM:
        try:
            page_texts = page_markdown_pymupdf4llm(doc)
        except Exception as exc:
            page_texts = page_markdown_basic(doc)
            degraded = True
            print(f"NOTE: structured extraction failed ({exc}); using plain-text "
                  "fallback for this document.", file=sys.stderr)
    else:
        page_texts = page_markdown_basic(doc)
    if len(page_texts) != n_pages:  # guard: keep page alignment exact
        page_texts = page_markdown_basic(doc)
        degraded = _HAVE_PYMUPDF4LLM

    body_parts: list[str] = []
    index_rows: list[dict] = []
    visuals_index: list[dict] = []
    totals = {"figures": 0, "raster_images": 0, "tables": 0, "scanned_pages": 0}

    for i in range(n_pages):
        page = doc[i]
        page_no = i + 1
        raw_md = page_texts[i] if i < len(page_texts) else ""
        images = detect_images(page)
        totals["raster_images"] += len(images)
        totals["tables"] += count_table_rule_rows(raw_md)

        scanned = (
            len(raw_md.strip()) < SCANNED_TEXT_CHARS
            and any(im["area_frac"] >= SCANNED_IMAGE_AREA_FRAC for im in images)
        )
        if scanned:
            totals["scanned_pages"] += 1

        text, entries = process_page(page_no, raw_md, scanned, bool(images))
        totals["figures"] += len(entries)
        index_rows.extend(entries)
        visuals_index.append({
            "page": page_no, "scanned": scanned,
            "placeholders": [{"token": e["token"], "kind": e["kind"],
                              "caption": e["caption"]} for e in entries],
        })

        section = [f"<!-- ===== PAGE {page_no} of {n_pages} ===== -->", "", f"## Page {page_no}", ""]
        section.append(text if text else "_(no extractable text on this page)_")
        body_parts.append("\n".join(section).rstrip() + "\n")

    doc.close()  # release the handle BEFORE copying/moving the source file

    # --- write the workspace ----------------------------------------------
    if workspace.exists() and args.force:
        shutil.rmtree(workspace)  # --force rebuilds cleanly (no stale pages/ etc.)
    workspace.mkdir(parents=True, exist_ok=True)
    dest_pdf = workspace / pdf_path.name
    try:
        if args.move:
            shutil.move(str(pdf_path), dest_pdf)
        else:
            shutil.copy2(pdf_path, dest_pdf)
    except Exception as exc:
        sys.exit(f"ERROR: could not place the PDF into the workspace: {exc}")

    render_script = (Path(__file__).resolve().parent / "render_page.py").as_posix()
    render_cmd = f'python "{render_script}" "{workspace.as_posix()}" <page>'

    src_sha = sha256_of(dest_pdf)
    src_bytes = dest_pdf.stat().st_size
    if not _HAVE_PYMUPDF4LLM:
        converter = "plain-text fallback (pymupdf4llm not installed)"
    elif degraded:
        converter = f"pymupdf4llm {pymupdf4llm.__version__} (degraded: plain-text fallback)"
    else:
        converter = f"pymupdf4llm {pymupdf4llm.__version__}"

    front_matter = "\n".join([
        "---",
        f"source_pdf: {yaml_escape(pdf_path.name)}",
        f"source_sha256: {yaml_escape(src_sha)}",
        f"source_bytes: {src_bytes}",
        f"pages: {n_pages}",
        f"figures_total: {totals['figures']}",
        f"raster_images_total: {totals['raster_images']}",
        f"tables_total: {totals['tables']}",
        f"scanned_pages: {totals['scanned_pages']}",
        f"generated_with: {yaml_escape(converter + f', pymupdf {pymupdf_version()}')}",
        f"default_render_dpi: {args.dpi}",
        f"render_command: {yaml_escape(render_cmd)}",
        "---",
        "",
    ])

    summary_lines = [
        f"# {pdf_path.name} — Markdown extract",
        "",
        "## What this file is (Markdown vs. the original PDF)",
        "",
        f"- **Text, headings, lists, and tables** from all {n_pages} page(s) are captured "
        "as Markdown below — read these directly.",
        "- **Images, figures, charts, diagrams, and photos are NOT embedded.** Each is "
        "replaced, at its position in the text, by a placeholder token such as "
        "`[[fig:p4:1]]` that carries its page number.",
        f"- The original is preserved alongside this file as `{dest_pdf.name}` "
        f"(SHA-256 `{src_sha[:16]}…`).",
        "",
        "## How to view a visual",
        "",
        "When a question needs the actual pixels of a figure (not just its caption), find "
        "its `[[fig:p<page>:…]]` placeholder, note the page number, then render that "
        "one page and read the resulting PNG:",
        "",
        "```bash",
        render_cmd,
        "```",
        "",
        "Rendering one page costs far fewer tokens than ingesting the whole PDF, so render "
        "only the pages you actually need to see.",
        "",
    ]
    if index_rows:
        summary_lines += [
            "## Figure & image index",
            "",
            "| Placeholder | Page | Caption / note |",
            "| --- | --- | --- |",
        ]
        for e in index_rows:
            cap = e["caption"] or (
                "scanned / image-only page" if e["kind"] == "scanned-page"
                else f"image{(' ' + e['dims']) if e['dims'] else ''}, no caption"
            )
            cap = cap.replace("|", "\\|")
            summary_lines.append(f"| `{e['token']}` | {e['page']} | {cap} |")
        summary_lines.append("")
    summary_lines += [
        "## Caveats",
        "",
        "- Scanned / image-only pages have little or no text here — render them to read.",
        "- Vector charts may have no extractable text; the caption is captured but the chart "
        "itself needs a render.",
        "- Complex multi-column or heavily designed layouts may reflow; render the page to "
        "confirm exact layout.",
        "",
        "---",
        "",
    ]

    md_path = workspace / f"{stem}.md"
    md_path.write_text(
        front_matter + "\n".join(summary_lines) + "\n".join(body_parts),
        encoding="utf-8",
    )

    manifest = {
        "source_pdf": pdf_path.name,
        "source_sha256": src_sha,
        "source_bytes": src_bytes,
        "pages": n_pages,
        "totals": totals,
        "generated_with": converter,
        "pymupdf_version": str(pymupdf_version()),
        "default_render_dpi": args.dpi,
        "markdown_file": md_path.name,
        "pdf_file": dest_pdf.name,
        "render_command_template": render_cmd,
        "visuals_index": visuals_index,
    }
    (workspace / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # --- report to the caller (Claude reads this) -------------------------
    print(json.dumps({
        "status": "ok",
        "workspace": workspace.as_posix(),
        "markdown": md_path.as_posix(),
        "manifest": (workspace / "manifest.json").as_posix(),
        "pdf": dest_pdf.as_posix(),
        "pages": n_pages,
        "figures_total": totals["figures"],
        "raster_images_total": totals["raster_images"],
        "tables_total": totals["tables"],
        "scanned_pages": totals["scanned_pages"],
        "converter": converter,
        "render_command_template": render_cmd,
    }, indent=2))
    if not _HAVE_PYMUPDF4LLM:
        print(
            "\nNOTE: pymupdf4llm is not installed, so a plain-text fallback was used "
            "(no headings/tables/inline image markers). For better Markdown run:\n"
            "  pip install pymupdf4llm",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

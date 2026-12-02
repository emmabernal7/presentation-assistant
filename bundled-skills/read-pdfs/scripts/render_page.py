#!/usr/bin/env python3
"""Render specific PDF page(s) to PNG so Claude can *see* a figure on demand.

This is the retrieval half of the `read-pdfs` skill. The Markdown produced by
``pdf_to_markdown.py`` contains placeholders like ``[[fig:p4:1]]`` instead of
embedded images. When the actual pixels of page 4 are needed, render just that
page and read the PNG — far cheaper than ingesting the whole PDF.

Usage::

    python scripts/render_page.py <workspace-or-pdf> <pages> [--dpi N] [--out DIR] [--force]

``<workspace-or-pdf>`` may be a workspace folder created by ``pdf_to_markdown.py``
or a direct path to a ``.pdf``. ``<pages>`` is 1-based and matches the page
numbers in the Markdown: e.g. ``4``, ``3-5``, ``1,4,7``, or ``2-3,9``.

Rendered pages are cached as ``pages/page-004@150dpi.png`` and reused on later
calls unless ``--force`` is given. The script prints the PNG paths as JSON so
the caller can Read them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:  # pragma: no cover
    try:
        import fitz
    except ImportError:
        sys.exit(
            "ERROR: PyMuPDF is required but not installed.\n"
            "Install the skill dependencies:  pip install -r requirements.txt"
        )

# 150 DPI renders text crisply enough to read while keeping the PNG small.
# Raise to ~200-300 for dense fine print; lower to ~100 for a quick glance.
DEFAULT_DPI = 150


def resolve_pdf(target: Path) -> tuple[Path, Path]:
    """Return ``(pdf_path, pages_dir)`` from a workspace folder or a PDF path."""
    target = target.expanduser().resolve()
    if target.is_file() and target.suffix.lower() == ".pdf":
        return target, target.parent / "pages"
    if target.is_dir():
        # Prefer <foldername>.pdf, else the sole PDF in the folder.
        preferred = target / f"{target.name}.pdf"
        if preferred.is_file():
            return preferred, target / "pages"
        pdfs = sorted(target.glob("*.pdf"))
        if len(pdfs) == 1:
            return pdfs[0], target / "pages"
        if not pdfs:
            sys.exit(f"ERROR: no .pdf found in workspace: {target}")
        sys.exit(
            f"ERROR: multiple PDFs in {target}; pass the .pdf path directly:\n  "
            + "\n  ".join(p.name for p in pdfs)
        )
    sys.exit(f"ERROR: not a PDF or workspace folder: {target}")


def parse_pages(spec: str, n_pages: int) -> list[int]:
    """Parse a 1-based page spec ('4', '3-5', '1,4,7', '2-3,9') into a sorted list."""
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            try:
                lo, hi = int(lo_s), int(hi_s)
            except ValueError:
                sys.exit(f"ERROR: invalid page range: {part!r}")
            if lo > hi:
                lo, hi = hi, lo
            pages.update(range(lo, hi + 1))
        else:
            try:
                pages.add(int(part))
            except ValueError:
                sys.exit(f"ERROR: invalid page number: {part!r}")
    valid = sorted(p for p in pages if 1 <= p <= n_pages)
    invalid = sorted(p for p in pages if not (1 <= p <= n_pages))
    if invalid:
        print(
            f"WARNING: ignoring out-of-range page(s) {invalid}; document has "
            f"{n_pages} page(s).",
            file=sys.stderr,
        )
    if not valid:
        sys.exit(f"ERROR: no valid pages in {spec!r} for a {n_pages}-page document.")
    return valid


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render specific PDF page(s) to PNG for visual inspection."
    )
    parser.add_argument("target", help="Workspace folder or path to a .pdf file.")
    parser.add_argument("pages", help="1-based page(s): '4', '3-5', '1,4,7', '2-3,9'.")
    parser.add_argument("--dpi", type=int, default=DEFAULT_DPI,
                        help=f"Render resolution (default: {DEFAULT_DPI}).")
    parser.add_argument("--out", help="Output directory (default: <workspace>/pages).")
    parser.add_argument("--force", action="store_true",
                        help="Re-render even if a cached PNG exists.")
    args = parser.parse_args()

    pdf_path, default_pages_dir = resolve_pdf(Path(args.target))
    out_dir = Path(args.out).expanduser().resolve() if args.out else default_pages_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        doc = fitz.open(pdf_path)
    except Exception as exc:
        sys.exit(f"ERROR: could not open PDF: {exc}")
    if doc.needs_pass:
        sys.exit("ERROR: PDF is password-protected; decrypt it first.")

    n_pages = doc.page_count
    pages = parse_pages(args.pages, n_pages)
    pad = max(3, len(str(n_pages)))
    zoom = args.dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    rendered: list[dict] = []
    for page_no in pages:
        png = out_dir / f"page-{page_no:0{pad}d}@{args.dpi}dpi.png"
        if png.exists() and not args.force:
            rendered.append({"page": page_no, "png": png.as_posix(), "cached": True})
            continue
        pix = doc[page_no - 1].get_pixmap(matrix=matrix, alpha=False)
        pix.save(png)
        rendered.append({"page": page_no, "png": png.as_posix(), "cached": False})
    doc.close()

    print(json.dumps(
        {"status": "ok", "pdf": pdf_path.as_posix(), "dpi": args.dpi,
         "rendered": rendered,
         "next": "Read the PNG path(s) above to view the page(s)."},
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

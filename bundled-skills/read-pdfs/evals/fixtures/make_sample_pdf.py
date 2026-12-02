#!/usr/bin/env python3
"""Regenerate the bundled sample.pdf fixture used by the read-pdfs evals.

A tiny, self-contained 2-page PDF with a captioned Figure 1 (a small raster
chart) and a ruled Table 1, so the skill is runnable out of the box::

    python evals/fixtures/make_sample_pdf.py

Requires pymupdf (a skill dependency).
"""
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:
    import fitz

OUT = Path(__file__).resolve().parent / "sample.pdf"


def bars_pix(w=220, h=140):
    """A simple RGB bar-chart raster (three ascending bars)."""
    samples = bytearray(b"\xff" * (w * h * 3))  # white background
    bars = [(0.15, 0.45), (0.40, 0.65), (0.65, 0.90)]  # (x0,x1) fractions
    heights = [0.45, 0.65, 0.88]
    for (x0f, x1f), hf in zip(bars, heights):
        x0, x1 = int(x0f * w), int(x1f * w)
        top = int((1 - hf) * h)
        for y in range(top, h):
            for x in range(x0, x1):
                i = (y * w + x) * 3
                samples[i], samples[i + 1], samples[i + 2] = 40, 90, 200
    return fitz.Pixmap(fitz.csRGB, w, h, bytes(samples), False)


def main():
    doc = fitz.open()

    p1 = doc.new_page()
    p1.insert_text((72, 80), "Sample Report", fontsize=20)
    p1.insert_text((72, 120),
                   "This sample demonstrates the read-pdfs skill: text and tables are\n"
                   "captured as Markdown, while the figure below becomes a placeholder.",
                   fontsize=11)
    p1.insert_image(fitz.Rect(72, 170, 312, 320), pixmap=bars_pix())
    p1.insert_text((72, 340), "Figure 1: Quarterly revenue by region (AMER, EMEA, APAC).",
                   fontsize=10)

    p2 = doc.new_page()
    p2.insert_text((72, 80), "Appendix: Datasets", fontsize=16)
    p2.insert_text((72, 110), "Table 1 lists the regions and their revenue.", fontsize=10)
    x0, y0, rowh, colw = 72, 140, 24, 130
    table = [["Region", "Revenue", "Growth"],
             ["AMER", "$4.2M", "+12%"],
             ["EMEA", "$3.1M", "+9%"],
             ["APAC", "$2.7M", "+21%"]]
    for r, row in enumerate(table):
        for c, cell in enumerate(row):
            rect = fitz.Rect(x0 + c * colw, y0 + r * rowh,
                             x0 + (c + 1) * colw, y0 + (r + 1) * rowh)
            p2.draw_rect(rect, color=(0, 0, 0), width=0.7)
            p2.insert_text((rect.x0 + 4, rect.y0 + 16), cell, fontsize=10)

    doc.save(OUT)
    doc.close()
    print(OUT.as_posix())


if __name__ == "__main__":
    main()

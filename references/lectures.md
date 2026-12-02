# Lecture, Study Guide & Chemistry Slides Workflow

Standard workflow for producing reproducible study guides, 2D molecular structures, and scientific presentations.

## 1. Grounding & Verified Sources
1. **NotebookLM (`notebooklm`):** before drafting any guide or lecture, query your course notebook via the `notebooklm` MCP server (`notebook_list` → `notebook_query`) to ground definitions, worked examples, and citations.
2. **Local PDF textbooks (`read-pdfs`):** for long reference books, use `read-pdfs` to index and search specific chapters without overflowing context.

## 2. Chemical & Visual Standards
- **Chemical equations:** always use LaTeX `mhchem` syntax:
  - Inline: `$\ce{2H2 + O2 -> 2H2O}$`
  - Display: `$$\ce{CH4(g) + 2O2(g) -> CO2(g) + 2H2O(l)}$$`
- **OMML filter for Office:** when rendering `.qmd` files to `.docx` or `.pptx` with Quarto, include `filters/mhchem-to-omml.lua` so chemical equations export as native editable Word/PowerPoint equations.
- **2D molecular structures (`rdkit`):**
  - Write a short Python script to render molecules from SMILES into transparent `.svg` or `.png` files.
  - Save outputs in `./molecules/` and embed them with relative paths.

## 3. Study Guides (`./guides/`)
1. Author source files in `./guides/<number>-<topic>.qmd` (or `.md` for the web portal in `./docs/guides/`).
2. Verify `quarto --version` is available.
3. Render to PDF or DOCX:
   ```powershell
   quarto render guides/01-topic.qmd --to pdf
   quarto render guides/01-topic.qmd --to docx --lua-filter filters/mhchem-to-omml.lua
   ```

## 4. Slide Decks (`./slides/`)
- **Recommended (Quarto):** build interactive HTML (`revealjs`), PDF, and PPTX from a single `.qmd` source:
  ```powershell
  quarto render slides/01-topic.qmd --to revealjs
  quarto render slides/01-topic.qmd --to pptx --lua-filter filters/mhchem-to-omml.lua
  ```
- **Alternative (Marp / `python-pptx`):** use `marp-cli` for lightweight Markdown decks or `python-pptx` when an exact institutional PowerPoint template is required.

## 5. Quality Checklist
- [ ] All chemical equations use `\ce{...}` and render cleanly.
- [ ] All RDKit molecule images exist in `./molecules/` and display properly.
- [ ] Citations match the verified sources retrieved from NotebookLM or PDFs.

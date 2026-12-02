---
name: presentation-assistant
description: >-
  Central teaching and seminar orchestrator for university courses, Chemistry
  lectures, scientific presentations, and Moodle LMS automation. Integrates
  NotebookLM source grounding, Quarto/Marp/PPTX slides with mhchem and RDKit
  2D structures, academic PDF processing, MkDocs Material publishing on GitHub
  Pages, GIFT/Moodle XML exam generation, safe Moodle browser automation, and
  optional TTS narration.
---

# Presentation Assistant (Teaching & Seminar Orchestrator)

Unified routing hub for **university lecture preparation, scientific seminars, bibliography grounding, course website publishing, and safe Moodle LMS automation**.

> **Golden Rule:** One authoritative tool per intent. Never publish grades, exams, or irreversible changes on Moodle without first showing a complete summary and receiving explicit user confirmation.

## Mandatory Initial Prompt (Mode Selection)

When starting a session with this skill (unless the user already specified a mode or single task), **ask before executing**:

1. **Which workflow mode would you like to use?**
   - **Targeted Mode (default):** a single focused task (draft a study guide or slide deck, generate RDKit molecular diagrams, process a PDF, build a GIFT/Moodle XML exam, update MkDocs, or upload a resource to Moodle).
   - **Full Lecture Mode (*end-to-end*):** runs the complete teaching pipeline:
     `NotebookLM / PDFs → Study Guide (.qmd/.md) + RDKit Molecules → Slides (Quarto/Marp/PPTX) → TTS Audio (optional) → Course Website (MkDocs) → Safe Moodle Upload`.
2. **What is the topic, unit, or source material?** (e.g., textbook chapter, NotebookLM notebook, `.qmd`/`.docx`/`.csv` file).

## Decision Table

| User Intent | Authoritative Skill / Reference | Workflow Order |
| :--- | :--- | :--- |
| **Ground lectures in verified textbooks & course notes** | `notebooklm` + `read-pdfs` | 1) Query course notebook (`notebook_query`) → 2) Index/search long local PDFs with `read-pdfs` → 3) Cite verified sources |
| **Create a Chemistry study guide or lecture notes** | [references/lectures.md](references/lectures.md) | 1) Grounded sources → 2) Author with LaTeX `mhchem` (`$\ce{...}$`) → 3) Render 2D molecules with RDKit in `./molecules/` → 4) Compile via Quarto + `filters/mhchem-to-omml.lua` |
| **Create lecture or seminar slides** | [references/lectures.md](references/lectures.md) | 1) Structure teaching outline → 2) Render via Quarto (`revealjs` / `pptx` / `pdf`) or Marp → 3) Use `python-pptx` for custom institutional templates |
| **Process, split, merge, OCR, or extract PDF tables** | `read-pdfs` (reading/analysis) or `pdf` (editing/building) | 1) Use `read-pdfs` to read/search long textbooks cleanly → 2) Use `pdf` to merge, split, rotate, OCR, or build PDFs |
| **Generate exams or question banks for Moodle** | `moodle-automation` + [references/moodle-automation.md](references/moodle-automation.md) | 1) Author drafts in `./exams/` → 2) Convert to GIFT (`py2gift`) or Moodle XML (`moodle_agent/moodle_quiz.py`) → 3) Validate syntax before import |
| **Upload lectures, create assignments, or enter grades in Moodle** | `moodle-automation` + [references/moodle-automation.md](references/moodle-automation.md) | 1) Read grades only from `./grades/` → 2) Automate via `moodle_assistant.py` (`browser-use` / Moodle API) → 3) **Pause and ask for explicit confirmation** before saving/publishing |
| **General browser automation or deterministic fallback** | `browser-use` (primary) / `playwright-cli` / `agent-browser` | 1) Use `browser-use` for LLM-guided web workflows → 2) Use `playwright-cli` or `agent-browser` for deterministic step-by-step control |
| **Publish or update the course website (GitHub Pages)** | [references/web-deploy.md](references/web-deploy.md) | 1) Update `mkdocs.yml` → 2) Validate with `mkdocs build --strict` → 3) `git push` to trigger `.github/workflows/deploy.yml` |
| **Generate voice narration for slides or lectures (TTS)** | [references/tts-audio.md](references/tts-audio.md) | 1) Clean narration script → 2) Choose engine (`edge-tts` cloud, or local `kokoro`/`piper1-gpl`/`coqui-ai-TTS`) → 3) Export MP3/WAV |

## Duplicate Resolution (Fixed Rules)

- **Moodle LMS tasks** → `moodle-automation` (`moodle_assistant.py` + `moodle_agent/`) is primary; use `moodle-cli` for quick read-only API lookups when a token is configured.
- **Browser automation** → `browser-use` by default; `playwright-cli` or `agent-browser` only when deterministic selectors/debugging are required.
- **Reading vs. editing PDFs** → `read-pdfs` for reading/searching long books; `pdf` for merging, splitting, OCR, or creating PDFs.
- **Chemical equations** → always use `mhchem` syntax (`$\ce{...}$`) and apply `filters/mhchem-to-omml.lua` when exporting to Word/PowerPoint.

## Specialized References

1. [references/lectures.md](references/lectures.md) — Study guides, 2D RDKit molecules, `mhchem-to-omml.lua`, and Quarto/Marp/PPTX slides.
2. [references/moodle-automation.md](references/moodle-automation.md) — `moodle_agent/` setup, GIFT/Moodle XML exams, gradebook entry, and strict safety rules.
3. [references/web-deploy.md](references/web-deploy.md) — `mkdocs-material` configuration, `--strict` validation, and GitHub Pages deployment.
4. [references/tts-audio.md](references/tts-audio.md) — Optional lecture narration with TTS engines.

## Execution Protocol

1. Run the **Mandatory Initial Prompt** if the mode (**Targeted** vs. **Full Lecture**) or source materials are unclear.
2. Route the intent via the **Decision Table** and read the matching guide in `references/` plus the target skill's `SKILL.md`.
3. In **Full Lecture Mode**, follow the order: **Sources (NotebookLM/PDF) → Guide + Molecules → Slides → Audio (optional) → MkDocs (`--strict`) → Moodle (with confirmation)**.
4. Never commit credentials, browser sessions, or real student grades to Git; always verify `.gitignore`.

# Presentation Assistant (Antigravity Global Skill & Teaching Toolkit)

Central orchestrator for **university teaching, Chemistry seminars, scientific study guides and slide decks, GitHub Pages course publishing, and safe Moodle LMS automation**, bundled with an **automated installer** for its **8 modular skills**, the `moodle_agent/` Python toolkit, and optional cloning of **15 external repositories**.

---

## Automated Installation (1 Command)

Clone the repository and run the installer (installs `presentation-assistant` into your global Antigravity skills folder, copies all 8 bundled skills, optionally installs Python dependencies, and lets you choose which external repo groups to clone):

```powershell
git clone https://github.com/emmabernal7/presentation-assistant.git
cd presentation-assistant
.\install.ps1
```

*(You can also double-click `install.bat`. For unattended installs: `.\install.ps1 -SkipOptional`, `.\install.ps1 -IncludeCoreRepos`, or `.\install.ps1 -IncludeAllRepos`.)*

---

## Workflow Modes

When invoking `presentation-assistant` (unless you request a specific task directly), the agent offers two modes:

1. **Targeted Mode (default):** run a single focused task (write a study guide or slide deck, draw 2D molecules with RDKit, process a PDF, generate a GIFT/Moodle XML exam, build MkDocs, or upload a resource to Moodle).
2. **Full Lecture Mode (*end-to-end*):** chains the complete teaching workflow:
   `NotebookLM / PDFs → Study Guide (.qmd/.md) + RDKit Molecules → Slides (Quarto/Marp/PPTX) → TTS Audio (optional) → MkDocs Site (--strict) → Safe Moodle Upload (with explicit confirmation)`.

---

## Included Ecosystem

### A. 8 Bundled Skills (`bundled-skills/`, installed automatically by `install.ps1`)
| Skill | Assigned Role |
| :--- | :--- |
| `moodle-automation` | Safe Moodle LMS automation: lecture uploads, GIFT/XML exams, assignments, and grades |
| `notebooklm` | Querying course notebooks and verified bibliographies via the NotebookLM MCP server |
| `browser-use` | LLM-guided browser automation over CDP (engine behind `moodle_agent/`) |
| `playwright-cli` | Deterministic browser control and web testing via Playwright CLI |
| `agent-browser` | Lightweight headless browser automation for agents |
| `moodle-cli` | Quick API queries for Moodle courses, files, deadlines, and grades |
| `read-pdfs` | Context-efficient reading and search across long academic textbooks and PDFs |
| `pdf` | PDF manipulation: merge, split, rotate, OCR, forms, and PDF generation |

### B. Packaged First-Party Tools
- **`moodle_assistant.py` + `moodle_agent/`:** CLI and MCP server for safe Moodle LMS automation with mandatory confirmation before publishing.
- **`filters/mhchem-to-omml.lua`:** Pandoc/Quarto Lua filter converting `mhchem` chemical equations into native editable OMML equations in Word and PowerPoint.
- **`templates/mkdocs.yml` & `templates/deploy.yml`:** Ready-to-use templates for publishing a course portal on GitHub Pages with MkDocs Material + MathJax.

### C. 15 Optional External Repositories (clonable by category via `install.ps1`)
- **Core (`core`):** `browser-use`, `playwright-mcp`, `marp-cli`, `mkdocs-material`.
- **Moodle (`moodle`):** `py2gift`, `moodle-cli`, `moodle-mcp`, `moodle-mcp-server`, `moodle-ai-assistant`.
- **Extra Browser (`browser`):** `playwright-cli`, `agent-browser`.
- **Voice / TTS (`tts`):** `edge-tts`, `kokoro`, `piper1-gpl`, `coqui-ai-TTS`.

---

## Moodle Safety Protocol

1. Copy `.env.example` to `.env` (git-ignored), set your `MOODLE_URL`, and run `python moodle_assistant.py login` to store your local session in `moodle_profile/`.
2. The agent **never** saves, submits, or publishes grades or student-visible exams without displaying a complete summary and receiving explicit confirmation (`MOODLE_CONFIRM_BEFORE_PUBLISH=true`).

---

## Repository Structure

```text
presentation-assistant/
├── SKILL.md                      # Main router (modes + Decision Table)
├── references/
│   ├── lectures.md               # Study guides, RDKit, mhchem-to-omml.lua & slides
│   ├── moodle-automation.md      # Moodle agent, GIFT/XML exams & safety rules
│   ├── web-deploy.md             # MkDocs Material (--strict) & GitHub Pages
│   └── tts-audio.md              # Optional lecture narration with TTS engines
├── bundled-skills/               # 8 portable skills ready to install
├── moodle_assistant.py + moodle_agent/  # Moodle CLI & MCP server
├── filters/mhchem-to-omml.lua    # Pandoc/Quarto chemical equation filter
├── templates/                    # mkdocs.yml & GitHub Actions deploy.yml
├── dependencies.json             # Manifest of 8 skills + 15 optional repos
├── requirements.txt              # Python dependencies
├── .env.example                  # Safe Moodle environment template
├── install.ps1 / install.bat     # Interactive automated installer
├── push_to_github.bat            # Syncs active skill and pushes to GitHub
└── README.md
```

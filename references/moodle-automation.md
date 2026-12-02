# Moodle LMS Automation & Strict Safety Workflow

Regulates teaching automation on any Moodle LMS instance using the bundled `moodle_agent/` package and the `moodle-automation` skill.

## 1. Secure Initial Setup
1. Copy `.env.example` to `.env` (git-ignored — **never** commit `.env`). Set `MOODLE_URL` to your Moodle site.
2. **Recommended login (no plaintext password stored):**
   ```powershell
   python moodle_assistant.py login
   ```
   Opens Chromium with a persistent local profile in `moodle_profile/` so you sign in once manually and reuse authenticated cookies.
3. Verify agent status:
   ```powershell
   python moodle_assistant.py estado
   ```

## 2. Exam & Question Bank Generation (GIFT / Moodle XML)
1. Store question drafts in `./exams/`.
2. Convert them for Moodle Question Bank import:
   - Via `moodle_agent/moodle_quiz.py` (Moodle XML / GIFT with formula and feedback support).
   - Or via `py2gift` for pure GIFT question banks.
3. Validate UTF-8 encoding and syntax before importing.

## 3. Uploading Lectures, Assignments & Gradebook Entry
- **Grades:** read grades **exclusively** from `.csv` or `.xlsx` files inside `./grades/` (git-ignored).
- **Primary tool:** `moodle_assistant.py` / MCP server (`browser-use` + optional Moodle Web Services API).
- **Fallback tools:** `playwright-cli` or `agent-browser` for deterministic UI steps, or `moodle-cli` for fast API lookups when a token is available.

## 4. CRITICAL SAFETY RULE
> **NEVER** click the final **"Save"**, **"Submit"**, or **"Publish grades"** button, and **NEVER** make an exam visible to students without first:
> 1. Showing the user a clear summary of all filled fields, target course, section, and attachments.
> 2. Receiving explicit confirmation from the user (`MOODLE_CONFIRM_BEFORE_PUBLISH=true`).

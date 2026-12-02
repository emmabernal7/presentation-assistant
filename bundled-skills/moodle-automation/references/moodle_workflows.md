# Moodle Teaching Workflows

## 1. Initial Setup
1. Copy `.env.example` to `.env` and set `MOODLE_URL=https://your-moodle-instance.edu`.
2. Run `python moodle_assistant.py login` to save your authenticated session in `moodle_profile/`.

## 2. Generating & Importing Exams (GIFT / Moodle XML)
1. Author question drafts in `./exams/` (JSON, Markdown, or structured text).
2. Convert them using `moodle_agent/moodle_quiz.py` (Moodle XML / GIFT) or `py2gift`.
3. Validate UTF-8 encoding and special characters (`\ce{...}` LaTeX formulas, escaping braces in GIFT).
4. Navigate to **Course → Question bank → Import**, select **Moodle XML** or **GIFT format**, upload the file, and pause for user confirmation before finalizing.

## 3. Uploading Lecture Materials
1. Verify the target course, topic/section name, and file paths (`./slides/`, `./guides/`).
2. Enable **Edit mode** in Moodle, add a **File** or **Folder** resource, attach the materials, and pause for explicit confirmation before saving/publishing.

## 4. Gradebook Entry
- Read grades exclusively from local `.csv` or `.xlsx` files inside `./grades/` (git-ignored).
- Fill fields carefully and **always stop for explicit user confirmation** before saving or releasing grades to students.
